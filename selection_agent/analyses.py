"""HTTP commands and persistent worker adapter for fixed existing-product analyses."""
import time
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .calculation import RULE_VERSION, calculate
from .evaluation_inputs import INPUT_CONTEXT_VERSION
from .db import Database
from .import_contract import FIELDS
from .imports import EvaluationContext, Scope, IssueView, DemandFactor
from .models import AnalysisJob, AnalysisResult, DataVersion, InputRecord, ValidationReport


class AnalysisInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version_id: str
    request_key: str = Field(min_length=1, max_length=100)
    context: EvaluationContext


class ExactValue(BaseModel):
    numerator: str
    denominator: str
    display: str


class MoneyValue(ExactValue):
    cents: str


class WindowResult(BaseModel):
    window: int
    rank: int | None
    deferred: bool
    reasons: list[str]
    issues: list[IssueView]
    risks: list[str]
    action: str
    demand: ExactValue | None
    available: ExactValue | None
    sold: ExactValue | None
    unmet: ExactValue | None
    remaining: ExactValue | None
    sell_through: ExactValue | None
    revenue: MoneyValue | None
    costs: dict[str, MoneyValue | None]
    profit: MoneyValue | None
    unrounded_profit: ExactValue | None


class ResultSummary(BaseModel):
    sku: str
    title: str
    recommendation_type: Literal['listed', 'new'] = 'listed'
    listing_status: str | None = None
    windows: dict[str, WindowResult]


class DailyResult(BaseModel):
    date: str
    opening: ExactValue | None
    supply: ExactValue | None
    available: ExactValue | None
    demand: ExactValue | None
    sold: ExactValue | None
    unmet: ExactValue | None
    remaining: ExactValue | None
    storage: MoneyValue | None


class HistoryPeriod(BaseModel):
    start: str
    end: str
    complete: bool
    missing_dates: list[str]
    uncovered_dates: list[str]
    invalid_records: list[str]
    observed_sales: ExactValue | None
    sales: ExactValue | None


class HistoryReference(BaseModel):
    timezone: str
    cutoff: str
    thirty_days: HistoryPeriod
    recent_week: HistoryPeriod
    previous_week: HistoryPeriod
    change_units: ExactValue | None
    change_percent: ExactValue | None
    change_reason: str | None
    sources: list[dict]


class DemandBasis(BaseModel):
    source_daily_rate: ExactValue | None
    factor: DemandFactor | None


class ResultDetail(ResultSummary):
    trajectory: list[DailyResult]
    daily_rate: ExactValue | None
    unit_parameters: dict[str, ExactValue | None]
    supply_dates: list[dict]
    evidence: list[dict]
    demand_basis: DemandBasis | None = None
    history_reference: HistoryReference | None = None
    inventory_summary: list[dict] = Field(default_factory=list)


class AnalysisView(BaseModel):
    id: str
    sequence: int
    version_id: str
    scope: Scope
    status: str
    rule_version: str
    context: dict
    created_at: int
    started_at: int | None
    finished_at: int | None
    failure_code: str | None
    fingerprint: str | None
    total_skus: int
    completed_skus: int


class AnalysisPage(BaseModel):
    total: int
    analyses: list[AnalysisView]


class ResultsPage(BaseModel):
    total: int
    ranked: int
    deferred: int
    results: list[ResultSummary]


def job_view(session, job):
    return AnalysisView(**{k: getattr(job, k) for k in ('id', 'sequence', 'version_id', 'scope', 'status',
        'rule_version', 'context', 'created_at', 'started_at', 'finished_at', 'failure_code', 'fingerprint')},
        total_skus=len(job.context['skus']), completed_skus=session.scalar(select(func.count()).select_from(
            AnalysisResult).where(AnalysisResult.analysis_id == job.id)) if job.status == 'completed' else 0)


def register_analysis_routes(app, settings, database, authorize):
    def get_job(session, scope, job_id, completed=False):
        job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id, AnalysisJob.scope == scope))
        if not job:
            raise HTTPException(404, 'not_found')
        if completed and job.status != 'completed':
            raise HTTPException(409, 'analysis_incomplete')
        return job

    @app.post('/api/workspaces/{scope}/analyses', response_model=AnalysisView, status_code=202)
    def create(scope: Scope, body: AnalysisInput, request: Request):
        context = body.context.model_dump(mode='json')
        if (len(set(context['skus'])) != len(context['skus']) or set(context['history_sources']) != set(context['skus']) or
                not set(context['assumptions']) <= set(context['skus']) or not body.request_key.strip()):
            raise HTTPException(422, 'invalid_request')
        context['skus'] = sorted(context['skus'])
        context['history_sources'] = {k: sorted(set(v)) for k, v in context['history_sources'].items()}
        with database.write() as session:
            user = authorize(request, session, scope, 'analyze')
            existing = session.scalar(select(AnalysisJob).where(AnalysisJob.owner_id == user.id,
                AnalysisJob.scope == scope, AnalysisJob.request_key == body.request_key))
            if existing:
                if existing.version_id != body.version_id or existing.context != context:
                    raise HTTPException(409, 'idempotency_conflict')
                return job_view(session, existing)
            version = session.get(DataVersion, body.version_id)
            if not version or version.scope != scope:
                raise HTTPException(404, 'not_found')
            if version.status != 'ready':
                raise HTTPException(409, 'version_not_ready')
            products = session.scalars(select(InputRecord).where(InputRecord.version_id == version.id, InputRecord.group == 'products')).all()
            known = {r.values['sku'] for r in products}
            if not set(context['skus']) <= known:
                raise HTTPException(422, 'invalid_request')
            job = AnalysisJob(id=str(uuid4()), version_id=version.id, scope=scope, owner_id=user.id,
                request_key=body.request_key, status='queued', rule_version=RULE_VERSION, context=context, created_at=int(time.time()))
            session.add(job)
            session.flush()
            return job_view(session, job)

    @app.get('/api/workspaces/{scope}/analyses', response_model=AnalysisPage)
    def listing(scope: Scope, request: Request, offset: int = 0, version_id: str | None = None):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            if offset < 0:
                raise HTTPException(422, 'invalid_request')
            query = select(AnalysisJob).where(AnalysisJob.scope == scope)
            if version_id is not None:
                query = query.where(AnalysisJob.version_id == version_id)
            return AnalysisPage(total=session.scalar(select(func.count()).select_from(query.subquery())),
                analyses=[job_view(session, j) for j in session.scalars(query.order_by(AnalysisJob.sequence.desc()).offset(offset).limit(20))])

    @app.get('/api/workspaces/{scope}/analyses/{job_id}', response_model=AnalysisView)
    def detail(scope: Scope, job_id: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            return job_view(session, get_job(session, scope, job_id))

    @app.get('/api/workspaces/{scope}/analyses/{job_id}/results', response_model=ResultsPage)
    def results(scope: Scope, job_id: str, request: Request, window: int = 30, offset: int = 0, kind: Literal['listed', 'new'] = 'listed'):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            job = get_job(session, scope, job_id, completed=True)
            if offset < 0 or window not in (7, 30):
                raise HTTPException(422, 'invalid_request')
            rank = AnalysisResult.rank_7 if window == 7 else AnalysisResult.rank_30
            query = select(AnalysisResult).where(AnalysisResult.analysis_id == job.id,
                func.coalesce(AnalysisResult.summary['recommendation_type'].as_string(), 'listed') == kind)
            ranked = session.scalar(select(func.count()).select_from(query.where(rank.is_not(None)).subquery()))
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            return ResultsPage(total=total, ranked=ranked, deferred=total-ranked,
                results=[r.summary for r in session.scalars(query.order_by(rank.asc().nulls_last(), AnalysisResult.sku).offset(offset).limit(20))])

    @app.get('/api/workspaces/{scope}/analyses/{job_id}/sku', response_model=ResultDetail)
    def sku_result(scope: Scope, job_id: str, sku: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            job = get_job(session, scope, job_id, completed=True)
            row = session.get(AnalysisResult, (job.id, sku))
            if row is None:
                raise HTTPException(404, 'not_found')
            return row.detail


def run_analysis_once(settings):
    database = Database(settings)
    try:
        with database.write() as session:
            job = session.scalar(select(AnalysisJob).where(AnalysisJob.status == 'queued').order_by(AnalysisJob.sequence).limit(1))
            if job is None:
                return False
            job.status, job.started_at = 'running', int(time.time())
            job_id, scope, version_id, context, rule = job.id, job.scope, job.version_id, job.context, job.rule_version
        try:
            if rule != RULE_VERSION:
                raise ValueError('Unavailable fixed rule')
            with Session(database.engine) as session:
                contract_version = session.get(DataVersion, version_id).contract_version
                groups = {g: [] for g in FIELDS}
                for row in session.scalars(select(InputRecord).where(InputRecord.version_id == version_id, InputRecord.scope == scope).order_by(InputRecord.ordinal)):
                    groups[row.group].append({'values': row.values, 'location': row.location})
                report = session.scalar(select(ValidationReport).where(ValidationReport.version_id == version_id,
                    ValidationReport.scope == scope, ValidationReport.kind == 'static'))
                static = report.issues
            result, fingerprint, problems = calculate(groups, context, static)
            if {v['sku'] for v in result} != set(context['skus']) or len(result) != len(context['skus']):
                raise ValueError('Incomplete analysis coverage')
            with database.write() as session:
                for row in result:
                    session.add(AnalysisResult(analysis_id=job_id, scope=scope, sku=row['sku'],
                        rank_7=row['windows']['7']['rank'], rank_30=row['windows']['30']['rank'], detail=row,
                        summary={k: row[k] for k in ('sku', 'title', 'recommendation_type', 'listing_status', 'windows')}))
                session.add(ValidationReport(id=str(uuid4()), version_id=version_id, scope=scope,
                    kind='context', created_at=int(time.time()), context=context | {'analysis_id': job_id,
                        'rule_version': RULE_VERSION, 'context_rule_version': INPUT_CONTEXT_VERSION,
                        'contract_version': contract_version}, issues=problems))
                job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id))
                job.status, job.fingerprint, job.finished_at = 'completed', fingerprint, int(time.time())
        except Exception:
            with database.write() as session:
                job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id))
                job.status, job.failure_code, job.finished_at = 'failed', 'RULE_UNAVAILABLE' if rule != RULE_VERSION else 'ANALYSIS_FAILED', int(time.time())
        return True
    finally:
        database.engine.dispose()
