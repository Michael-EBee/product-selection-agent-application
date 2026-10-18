"""Scoped questions and history; writes only AI records, never business state."""
from copy import deepcopy
import hashlib
import time
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import select,func
from sqlalchemy.orm import Session

from .ai_summary import build_summary,canonical,check_body_text,check_simulated_inputs,configure_provider,private_terms
from .ai_types import AiRequestView,AiRetry,AiStatus,ConversationView,QuestionInput
from .imports import Scope
from .models import AiRequest,AnalysisJob,AnalysisResult,CommandReceipt


def request_view(row):
    now=time.time()
    return AiRequestView(**{k:getattr(row,k) for k in ('id','sequence','analysis_id','version_id','scope','actor_id','actor_name',
        'language','status','provider_kind','created_at','started_at','finished_at','failure_code','retry_of_id','selection',
        'request_body','sent_body','evidence_map','answer')},is_simulated=row.provider_kind=='stub',
        queue_seconds=max(0,(row.started_at or row.finished_at or now)-row.created_at),
        execution_seconds=max(0,(row.finished_at or now)-row.started_at) if row.started_at is not None else None)


def register_ai_routes(app,settings,database,authorize):
    def get_job(session,scope,aid):
        job=session.scalar(select(AnalysisJob).where(AnalysisJob.id==aid,AnalysisJob.scope==scope))
        if job is None:
            raise HTTPException(404,'not_found')
        actual=set(session.scalars(select(AnalysisResult.sku).where(AnalysisResult.analysis_id==aid)))
        if job.status!='completed' or actual!=set(job.context['skus']):
            raise HTTPException(409,'analysis_incomplete')
        return job

    def get_request(session,scope,rid):
        row=session.scalar(select(AiRequest).where(AiRequest.id==rid,AiRequest.scope==scope))
        if row is None:
            raise HTTPException(404,'not_found')
        return row

    def execute(scope,request,body,target,operation,prepare):
        signature=hashlib.sha256(canonical({'operation':operation,'target':target,'body':body.model_dump(exclude={'request_key'})}).encode()).hexdigest()
        with database.write() as session:
            user=authorize(request,session,scope,'ask')
            receipt=session.get(CommandReceipt,(user.id,scope,body.request_key))
            if receipt:
                if receipt.signature!=signature:
                    raise HTTPException(409,'idempotency_conflict')
                return request_view(get_request(session,scope,receipt.result['ai_request_id']))
            job,payload,mapping,selection,retry_of=prepare(session)
            now=time.time();enabled=settings.ai_mode in {'stub','glm'}
            row=AiRequest(id=str(uuid4()),analysis_id=job.id,version_id=job.version_id,scope=scope,
                actor_id=user.id,actor_name=user.username,request_key=body.request_key,language=body.language,
                status='queued' if enabled else 'failed',provider_kind=settings.ai_mode,created_at=now,
                finished_at=None if enabled else now,failure_code=None if enabled else 'AI_NOT_CONFIGURED',
                retry_of_id=retry_of,selection=selection,request_body=payload,evidence_map=mapping)
            session.add(row);session.flush()
            session.add(CommandReceipt(actor_id=user.id,scope=scope,request_key=body.request_key,operation=operation,
                signature=signature,result={'ai_request_id':row.id},created_at=int(now)))
            return request_view(row)

    @app.post('/api/workspaces/{scope}/analyses/{aid}/questions',response_model=AiRequestView,status_code=202)
    def question(scope:Scope,aid:str,body:QuestionInput,request:Request):
        def prepare(session):
            job=get_job(session,scope,aid)
            payload,mapping=build_summary(session,job,body,settings.ai_mode)
            return job,payload,mapping,body.model_dump(exclude={'request_key','question','language'}),None
        return execute(scope,request,body,aid,'ai_question',prepare)

    @app.post('/api/workspaces/{scope}/ai/requests/{rid}/retry',response_model=AiRequestView,status_code=202)
    def retry(scope:Scope,rid:str,body:AiRetry,request:Request):
        def prepare(session):
            old=get_request(session,scope,rid)
            if old.status!='failed':
                raise HTTPException(409,'ai_not_failed')
            job=get_job(session,scope,old.analysis_id)
            payload=deepcopy(old.request_body)
            payload['summary']['language']=body.language
            if settings.ai_mode=='glm':
                check_simulated_inputs(session,job)
            configure_provider(payload,settings.ai_mode)
            check_body_text(payload,private_terms(session,job))
            return job,payload,deepcopy(old.evidence_map),deepcopy(old.selection),old.id
        return execute(scope,request,body,rid,'ai_retry',prepare)

    @app.get('/api/workspaces/{scope}/analyses/{aid}/conversation',response_model=ConversationView)
    def conversation(scope:Scope,aid:str,request:Request,offset:int=0):
        with Session(database.engine) as session:
            authorize(request,session,scope)
            job=get_job(session,scope,aid)
            if offset<0:
                raise HTTPException(422,'invalid_request')
            query=select(AiRequest).where(AiRequest.analysis_id==aid,AiRequest.scope==scope)
            return ConversationView(analysis_id=aid,version_id=job.version_id,
                total=session.scalar(select(func.count()).select_from(query.subquery())),
                requests=[request_view(r) for r in session.scalars(query.order_by(AiRequest.sequence.desc()).offset(offset).limit(20))])

    @app.get('/api/workspaces/{scope}/ai/requests/{rid}',response_model=AiRequestView)
    def detail(scope:Scope,rid:str,request:Request):
        with Session(database.engine) as session:
            authorize(request,session,scope)
            return request_view(get_request(session,scope,rid))

    @app.get('/api/workspaces/{scope}/ai/status',response_model=AiStatus)
    def status(scope:Scope,request:Request):
        with Session(database.engine) as session:
            authorize(request,session,scope)
            return AiStatus(mode=settings.ai_mode,is_simulated=settings.ai_mode=='stub',deadline_seconds=settings.ai_timeout_seconds,
                queued=session.scalar(select(func.count()).select_from(AiRequest).where(AiRequest.status=='queued')),
                running=session.scalar(select(func.count()).select_from(AiRequest).where(AiRequest.status=='running')))
