"""Append-only scenarios overlay copied inputs and reuse the deterministic calculator."""
from copy import deepcopy
from datetime import date, datetime, time as midnight
import hashlib
import json
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .analyses import AnalysisView, ResultDetail, job_view
from .calculation import RULE_VERSION, calculate
from .import_contract import FIELDS
from .import_validation import static_report
from .imports import Scope
from .models import AnalysisJob, AnalysisResult, AnalysisScenario, Attachment, CommandReceipt, InputRecord
from .scenario_types import ScenarioInput, ScenarioSave, ScenarioView, SupplyPlanView


class ScenarioPreview(BaseModel):
    before: ResultDetail
    after: ResultDetail
    scenario: ScenarioInput


def scenario_view(session, job_id):
    row = session.get(AnalysisScenario, job_id)
    return None if row is None else ScenarioView(**row.payload, parent_analysis_id=row.parent_analysis_id,
        sku=row.sku, actor_id=row.actor_id, actor_name=row.actor_name, created_at=row.created_at)


def copy_scenario(session, original_id, new_id):
    original = session.get(AnalysisScenario, original_id)
    if original:
        session.add(AnalysisScenario(**{k: getattr(original, k) for k in AnalysisScenario.__table__.columns.keys()
            if k != 'analysis_id'}, analysis_id=new_id))


def apply_scenario(groups, records, scenario):
    """Only this row's two dates and this SKU's explicitly reviewed storage plan change."""
    target = records[scenario['target_input_id']]
    sku = target.values['sku']
    row = next(r for r in groups['inventory'] if r['values']['record_id'] == target.values['record_id'])
    v = row['values']
    proposed = scenario['proposed']
    v['arrival_date'] = proposed['arrival']
    available = proposed['available']
    v['available_date'] = available if available and len(available) == 10 else None
    v['available_at'] = available if available and len(available) != 10 else None
    natures = json.loads(v['field_natures'] or '{}')
    natures.update({k:scenario['nature'] for k in ('arrival_date','available_date','available_at')})
    v['field_natures'] = json.dumps(natures, sort_keys=True)
    v['plan_basis'] = scenario['basis']
    storage = scenario['storage']
    source_ids = {target.values['source_id']}
    if storage['mode'] != 'keep':
        groups['costs'] = [r for r in groups['costs'] if not (r['values']['sku']==sku and r['values']['item']=='w')]
        ids = {r['values']['record_id'] for rows in groups.values() for r in rows}
        for index, plan in enumerate(storage['plans']):
            source = records[plan['source_input_id']]
            source_ids.add(source.values['source_id'])
            values = dict.fromkeys(FIELDS['costs'])
            base = f"SCENARIO-{target.values['record_id']}-{index}"
            record_id, suffix = base, 1
            while record_id in ids:
                record_id = f'{base}-{suffix}'
                suffix += 1
            ids.add(record_id)
            values.update(record_id=record_id, source_id=source.values['source_id'], sku=sku,
                item='w', nature=plan['nature'], original_ref=plan['original_ref'], conversion_basis=storage['basis'],
                currency='AUD', original_unit='per_day', original_value=plan['aud_amount'], aud_amount=plan['aud_amount'],
                warehouse_scope=plan['warehouse_scope'], valid_from=plan['valid_from'], valid_to=plan['valid_to'],
                basis=plan['basis'], tax_basis=plan['tax_basis'])
            groups['costs'].append({'values':values, 'location':{'scenario_target':target.id,'storage_plan':index}})
    return scenario | {'sku':sku, 'source_ids':sorted(source_ids)}


def effective_inputs(session, job):
    records = {r.id:r for r in session.scalars(select(InputRecord).where(InputRecord.version_id==job.version_id,
        InputRecord.scope==job.scope).order_by(InputRecord.ordinal))}
    groups = {g:[] for g in FIELDS}
    for row in records.values():
        groups[row.group].append({'values':deepcopy(row.values), 'location':row.location})
    chain = []
    current = session.get(AnalysisScenario, job.id)
    while current is not None:
        chain.append(current)
        current = session.get(AnalysisScenario, current.parent_analysis_id)
    assumptions = [apply_scenario(groups,records,row.payload) for row in reversed(chain)]
    return groups, records, assumptions


def calculate_scenario(groups, context, static, assumptions, on_batch=None):
    def annotate(rows):
        for row in rows:
            used = [a for a in assumptions if a['sku']==row['sku']]
            if used:
                row['scenario_assumptions'] = used
                for w in row['windows'].values():
                    w['risks'].append('SCENARIO_ASSUMPTION')
                    if any(a['nature']=='simulated' for a in used):
                        if 'SIMULATED_INPUT' not in w['risks']:
                            w['risks'].append('SIMULATED_INPUT')
        if on_batch:
            on_batch(rows)
    return calculate(groups, context, static, on_batch=annotate)


def scenario_static(session, job, groups):
    names = set(session.scalars(select(Attachment.name).where(Attachment.version_id==job.version_id,
        Attachment.scope==job.scope,Attachment.kind=='attachment')))
    return static_report(groups,names)


def register_scenario_routes(app, settings, database, authorize):
    def parent_job(session, scope, aid):
        job = session.scalar(select(AnalysisJob).where(AnalysisJob.id==aid, AnalysisJob.scope==scope))
        if job is None:
            raise HTTPException(404,'not_found')
        actual = set(session.scalars(select(AnalysisResult.sku).where(AnalysisResult.analysis_id==aid)))
        if job.status!='completed' or actual!=set(job.context['skus']):
            raise HTTPException(409,'analysis_incomplete')
        if job.rule_version!=RULE_VERSION:
            raise HTTPException(409,'rule_unavailable')
        return job

    def prepare(session, job, body):
        groups, records, assumptions = effective_inputs(session, job)
        target = records.get(body.target_input_id)
        if target is None or target.group!='inventory' or target.values['record_type']!='plan':
            raise HTTPException(404,'not_found')
        sku = target.values['sku']
        if sku not in job.context['skus']:
            raise HTTPException(422,'scenario_scope')
        old = next(r['values'] for r in groups['inventory'] if r['values']['record_id']==target.values['record_id'])
        try:
            if not isinstance(json.loads(old['field_natures'] or '{}'),dict):
                raise ValueError()
        except (ValueError,TypeError):
            raise HTTPException(422,'scenario_target_invalid') from None
        original = {'arrival':old['arrival_date'] or None, 'available':old.get('available_at') or old['available_date'] or None}
        payload = ScenarioInput.model_validate(body.model_dump()).model_dump(mode='json')
        if payload['original'] != original:
            raise HTTPException(409,'scenario_original_changed')
        new = payload['proposed']
        arrival = date.fromisoformat(new['arrival']) if new['arrival'] else None
        zone = ZoneInfo(job.context['timezone'])
        def instant(value):
            if value is None:
                return None
            return datetime.combine(date.fromisoformat(value),midnight(),zone) if len(value)==10 else datetime.fromisoformat(value)
        available = instant(new['available'])
        old_arrival = date.fromisoformat(original['arrival']) if original['arrival'] else None
        old_available = instant(original['available'])
        if (old_arrival and (arrival is None or arrival < old_arrival) or
            old_available and (available is None or available < old_available) or
            arrival and available and arrival > available.astimezone(zone).date() or
            arrival == old_arrival and available == old_available):
            raise HTTPException(422,'scenario_dates')
        # Replacement covers the original warehouse scopes, even when individual days/amounts remain unknown.
        warehouses = {r['values']['warehouse_scope'] for r in groups['costs'] if r['values']['sku']==sku and r['values']['item']=='w'}
        if body.storage.mode=='replace' and not warehouses <= {p.warehouse_scope for p in body.storage.plans}:
            raise HTTPException(422,'scenario_warehouses')
        for plan in body.storage.plans:
            source = records.get(plan.source_input_id)
            if source is None or source.group!='sources':
                raise HTTPException(404,'not_found')
        assumptions.append(apply_scenario(groups,records,payload))
        return payload, sku, groups, assumptions

    @app.get('/api/workspaces/{scope}/analyses/{aid}/supply-plans', response_model=list[SupplyPlanView])
    def plans(scope:Scope, aid:str, sku:str, request:Request):
        with Session(database.engine) as session:
            authorize(request,session,scope)
            job = parent_job(session,scope,aid)
            if sku not in job.context['skus']:
                raise HTTPException(404,'not_found')
            groups, records, _ = effective_inputs(session,job)
            ids = {r.values['record_id']:r.id for r in records.values() if r.group=='inventory'}
            return [SupplyPlanView(input_id=ids[r['values']['record_id']],values=r['values']) for r in groups['inventory']
                if r['values']['sku']==sku and r['values']['record_type']=='plan']

    @app.post('/api/workspaces/{scope}/analyses/{aid}/scenario-preview', response_model=ScenarioPreview)
    def preview(scope:Scope, aid:str, body:ScenarioInput, request:Request):
        with Session(database.engine) as session:
            authorize(request,session,scope,'analyze')
            job = parent_job(session,scope,aid)
            payload, sku, groups, assumptions = prepare(session,job,body)
            static = scenario_static(session,job,groups)
            ctx = job.context | {'skus':[sku], 'history_sources':{sku:job.context['history_sources'][sku]},
                'assumptions':{sku:job.context['assumptions'][sku]} if sku in job.context['assumptions'] else {}}
            result, _, _ = calculate_scenario(groups,ctx,static,assumptions)
            before = deepcopy(session.get(AnalysisResult,(job.id,sku)).detail)
            after = result[0]
            for detail in (before,after):
                for w in detail['windows'].values():
                    w['rank'] = None
            return ScenarioPreview(before=before,after=after,scenario=payload)

    @app.post('/api/workspaces/{scope}/analyses/{aid}/scenarios', response_model=AnalysisView, status_code=202)
    def save(scope:Scope, aid:str, body:ScenarioSave, request:Request):
        payload = body.model_dump(mode='json',exclude={'request_key','confirm'})
        signature = hashlib.sha256(json.dumps({'operation':'scenario','parent':aid,'payload':payload},sort_keys=True).encode()).hexdigest()
        with database.write() as session:
            user = authorize(request,session,scope,'analyze')
            receipt = session.get(CommandReceipt,(user.id,scope,body.request_key))
            if receipt:
                if receipt.signature!=signature:
                    raise HTTPException(409,'idempotency_conflict')
                return job_view(session,session.scalar(select(AnalysisJob).where(AnalysisJob.id==receipt.result['job_id'])))
            if session.scalar(select(AnalysisJob).where(AnalysisJob.owner_id==user.id,AnalysisJob.scope==scope,AnalysisJob.request_key==body.request_key)):
                raise HTTPException(409,'idempotency_conflict')
            parent = parent_job(session,scope,aid)
            payload, sku, _, _ = prepare(session,parent,ScenarioInput.model_validate(payload))
            now = int(time.time())
            job = AnalysisJob(id=str(uuid4()),version_id=parent.version_id,scope=scope,owner_id=user.id,
                request_key=body.request_key,status='queued',rule_version=parent.rule_version,context=deepcopy(parent.context),created_at=now,batch_size=100)
            session.add(job); session.flush()
            session.add(AnalysisScenario(analysis_id=job.id,parent_analysis_id=parent.id,version_id=job.version_id,scope=scope,
                target_input_id=body.target_input_id,sku=sku,payload=payload,actor_id=user.id,actor_name=user.username,created_at=now))
            session.add(CommandReceipt(actor_id=user.id,scope=scope,request_key=body.request_key,operation='scenario',signature=signature,
                result={'job_id':job.id},created_at=now))
            session.flush()
            return job_view(session,job)
