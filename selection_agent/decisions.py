"""Source review and candidate state changes under one short BEGIN IMMEDIATE transaction."""
import hashlib
import json
import time
from datetime import date, datetime, time as midnight, timedelta
from fractions import Fraction
from typing import Annotated, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .analyses import ResultSummary
from .calculation import simulated
from .imports import Scope
from .models import (AnalysisJob, AnalysisResult, CandidateSubmission, CommandReceipt,
                     DataVersion, EventReview, InputRecord, SourceReview, SubmissionEvent)
from .scenario_types import ScenarioView


def nonblank(value):
    if not value.strip():
        raise ValueError('An explicit value is required')
    return value


Text = Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(nonblank)]


class Command(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_key: Annotated[str, Field(min_length=1, max_length=100), AfterValidator(nonblank)]


class ReviewEvidence(BaseModel):
    model_config = ConfigDict(extra='forbid')
    materials: Text
    scope: Text
    mapping: Text
    natures: Text
    issues: Text


class ReviewInput(Command):
    status: Literal['pending','reviewed','insufficient','conflict']
    method: Text
    evidence: ReviewEvidence
    conclusion: Text
    limitations: Text


class SubmitInput(Command):
    analysis_id: str
    sku: str
    window: Literal[7,30]
    previous_id: str | None = None


class DecisionInput(Command):
    decision: Literal['accepted','rejected']
    reason: Text


class WithdrawInput(Command):
    reason: str = Field(default='', max_length=4000)


class ReviewView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    sequence: int
    source_record_id: str
    version_id: str
    scope: Scope
    actor_id: str
    actor_name: str
    actor_role: str
    test_owner: bool
    created_at: int
    status: str
    method: str
    evidence: ReviewEvidence
    conclusion: str
    limitations: str
    contains_simulated: bool


class SourceState(BaseModel):
    source_record_id: str
    source_id: str
    status: str
    review: ReviewView | None


class Blocker(BaseModel):
    code: str
    source_record_id: str | None = None
    source_id: str | None = None
    status: str | None = None


class Eligibility(BaseModel):
    allowed: bool
    blockers: list[Blocker]
    current_sources: list[SourceState]


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    actor_id: str
    actor_name: str
    actor_role: str
    test_owner: bool
    created_at: int
    reason: str
    reviews: list[ReviewView]


class SubmissionView(BaseModel):
    id: str
    sequence: int
    analysis_id: str
    version_id: str
    scope: Scope
    sku: str
    window: int
    recommendation_type: str
    submitter_id: str
    created_at: int
    status: str
    previous_id: str | None
    contains_simulated: bool
    test_exercise: bool
    evaluation_date: str
    timezone: str
    rule_version: str
    candidate: ResultSummary
    eligibility: Eligibility
    events: list[EventView]
    other_versions: bool
    newer_analyses: bool
    scenario: ScenarioView | None = None


class CommandResult(BaseModel):
    executed: bool
    reason: str
    blockers: list[Blocker] = Field(default_factory=list)
    review: ReviewView | None = None
    current_source: SourceState | None = None
    submission: SubmissionView | None = None


class ReviewPage(BaseModel):
    total: int
    current: SourceState
    reviews: list[ReviewView]


class SubmissionPage(BaseModel):
    total: int
    submissions: list[SubmissionView]


class CandidateHistory(SubmissionPage):
    eligibility: Eligibility


def latest_review(session, source):
    return session.scalar(select(SourceReview).where(SourceReview.source_record_id == source.id,
        SourceReview.version_id == source.version_id, SourceReview.scope == source.scope).order_by(SourceReview.sequence.desc()).limit(1))


def source_state(session, source):
    latest = latest_review(session, source)
    return SourceState(source_record_id=source.id, source_id=source.values['source_id'],
        status=latest.status if latest else 'pending', review=ReviewView.model_validate(latest) if latest else None)


def source_projections(session, sources):
    return [{'id': s.id, 'values': s.values, 'location': s.location, 'verification': state.status,
             'review_id': state.review.id if state.review else None, 'test_exercise': s.scope == 'test'}
            for s in sources for state in [source_state(session, s)]]


def source_is_simulated(session, source):
    rows = session.scalars(select(InputRecord).where(InputRecord.version_id == source.version_id,
        InputRecord.scope == source.scope, InputRecord.values['source_id'].as_string() == source.values['source_id']))
    return source.values['declaration'] == 'simulated' or any(simulated({'values': r.values}) for r in rows)


def source_dependencies(detail, context, sku, window):
    """Only inputs used for this candidate/window; reference or excluded future rows do not gate it."""
    start = datetime.combine(date.fromisoformat(context['evaluation_date']), midnight(), ZoneInfo(context['timezone']))
    end = start.date() + timedelta(days=window - 1)
    ids = set(context['history_sources'].get(sku, []))
    plan_days = {p['record_id']: p['available_day'] for p in detail['supply_dates']}
    for row in detail['evidence']:
        v = row['values']
        if v.get('sku') != sku:
            continue
        used = 'listing_status' in v
        if v.get('record_type') == 'stock':
            used = any(v.get(k) and datetime.fromisoformat(v[k]) == start for k in ('snapshot_at','adjustment_at'))
        elif v.get('record_type') == 'plan':
            day = plan_days.get(v['record_id'])
            used = bool(day and start.date().isoformat() <= day <= end.isoformat() and int(v['quantity']) > 0)
        elif 'item' in v:
            used = bool(v['valid_from'] and v['valid_to'] and v['valid_from'] <=
                (end.isoformat() if v['item'] == 'w' else start.date().isoformat()) and v['valid_to'] >= start.date().isoformat())
        if used:
            ids.add(v['source_id'])
    return ids


def candidate_state(session, scope, analysis_id, sku, window):
    job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == analysis_id, AnalysisJob.scope == scope))
    if job is None:
        raise HTTPException(404, 'not_found')
    row = session.get(AnalysisResult, (analysis_id, sku))
    blockers = []
    actual = set(session.scalars(select(AnalysisResult.sku).where(AnalysisResult.analysis_id == job.id)))
    if job.status != 'completed' or actual != set(job.context['skus']):
        blockers.append(Blocker(code='analysis_incomplete'))
    if row is None:
        if job.status == 'completed':
            raise HTTPException(404, 'not_found')
        return job, None, Eligibility(allowed=False, blockers=blockers, current_sources=[])
    w = row.detail['windows'][str(window)]
    a = w['available']
    if w['deferred'] or w['rank'] is None or a is None or Fraction(int(a['numerator']), int(a['denominator'])) <= 0 or w['profit'] is None:
        blockers.append(Blocker(code='candidate_unavailable'))
    ids = source_dependencies(row.detail, job.context, sku, window)
    sources = session.scalars(select(InputRecord).where(InputRecord.version_id == job.version_id,
        InputRecord.scope == scope, InputRecord.group == 'sources', InputRecord.values['source_id'].as_string().in_(ids))).all()
    if {s.values['source_id'] for s in sources} != ids or not ids:
        blockers.append(Blocker(code='source_missing'))
    states = [source_state(session, s) for s in sorted(sources, key=lambda r: r.values['source_id'])]
    for state in states:
        if state.status != 'reviewed':
            blockers.append(Blocker(code='source_unreviewed', source_record_id=state.source_record_id,
                source_id=state.source_id, status=state.status))
    is_simulated = 'SIMULATED_INPUT' in w['risks'] or any(source_is_simulated(session, s) for s in sources)
    if scope == 'formal' and is_simulated:
        blockers.append(Blocker(code='simulated_formal_forbidden'))
    return job, row, Eligibility(allowed=not blockers, blockers=blockers, current_sources=states)


def submission_view(session, sub):
    from .scenarios import scenario_view
    job, row, eligibility = candidate_state(session, sub.scope, sub.analysis_id, sub.sku, sub.window)
    events = []
    for event in session.scalars(select(SubmissionEvent).where(SubmissionEvent.submission_id == sub.id).order_by(SubmissionEvent.sequence)):
        reviews = session.scalars(select(SourceReview).join(EventReview, EventReview.review_id == SourceReview.id).where(
            EventReview.event_id == event.id).order_by(SourceReview.sequence)).all()
        events.append(EventView(**{k: getattr(event, k) for k in EventView.model_fields if k != 'reviews'},
            reviews=[ReviewView.model_validate(r) for r in reviews]))
    version = session.get(DataVersion, sub.version_id)
    other_versions = session.scalar(select(func.count()).select_from(DataVersion).where(DataVersion.scope == sub.scope,
        DataVersion.id != sub.version_id, DataVersion.created_at >= version.created_at)) > 0
    newer_analyses = session.scalar(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.scope == sub.scope,
        AnalysisJob.sequence > job.sequence)) > 0
    return SubmissionView(**{k: getattr(sub,k) for k in ('id','sequence','analysis_id','version_id','scope','sku','window',
        'recommendation_type','submitter_id','created_at','status','previous_id','contains_simulated')},
        test_exercise=sub.scope == 'test', evaluation_date=job.context['evaluation_date'], timezone=job.context['timezone'],
        rule_version=job.rule_version, candidate=row.summary, eligibility=eligibility, events=events,
        other_versions=other_versions, newer_analyses=newer_analyses, scenario=scenario_view(session,job.id))


def actor_values(user, scope):
    return dict(actor_id=user.id, actor_name=user.username, actor_role=user.role,
                test_owner=user.is_test_owner and scope == 'test', created_at=int(time.time()))


def append_event(session, sub, user, kind, reason, states=()):
    event = SubmissionEvent(id=str(uuid4()), submission_id=sub.id, version_id=sub.version_id, scope=sub.scope,
        kind=kind, reason=reason, **actor_values(user, sub.scope))
    session.add(event)
    session.flush()
    for state in states:
        session.add(EventReview(event_id=event.id, source_record_id=state.source_record_id, review_id=state.review.id,
            version_id=sub.version_id, scope=sub.scope))


def register_decision_routes(app, settings, database, authorize):
    def get_source(session, scope, version_id, source_id):
        source = session.scalar(select(InputRecord).where(InputRecord.id == source_id, InputRecord.version_id == version_id,
            InputRecord.scope == scope, InputRecord.group == 'sources'))
        if source is None:
            raise HTTPException(404, 'not_found')
        return source

    def get_submission(session, scope, submission_id):
        sub = session.scalar(select(CandidateSubmission).where(CandidateSubmission.id == submission_id, CandidateSubmission.scope == scope))
        if sub is None:
            raise HTTPException(404, 'not_found')
        return sub

    def render(session, outcome, replay=False):
        review = session.scalar(select(SourceReview).where(SourceReview.id == outcome['review_id'])) if outcome.get('review_id') else None
        sub = session.scalar(select(CandidateSubmission).where(CandidateSubmission.id == outcome['submission_id'])) if outcome.get('submission_id') else None
        return CommandResult(executed=False if replay else outcome['executed'], reason='replayed' if replay else outcome['reason'],
            blockers=outcome.get('blockers', []), review=ReviewView.model_validate(review) if review else None,
            current_source=source_state(session, session.get(InputRecord, review.source_record_id)) if review else None,
            submission=submission_view(session, sub) if sub else None)

    def execute(scope, request, permission, operation, target, body, perform):
        with database.write() as session:
            user = authorize(request, session, scope, permission)
            signature = hashlib.sha256(json.dumps({'operation':operation,'target':target,'body':body.model_dump(mode='json')},
                sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            old = session.get(CommandReceipt, (user.id, scope, body.request_key))
            if old:
                if old.signature != signature:
                    raise HTTPException(409, 'idempotency_conflict')
                return render(session, old.result, replay=True)
            outcome = perform(session, user)
            session.add(CommandReceipt(actor_id=user.id, scope=scope, request_key=body.request_key, operation=operation,
                signature=signature, result=outcome, created_at=int(time.time())))
            session.flush()
            return render(session, outcome)

    @app.get('/api/workspaces/{scope}/versions/{version_id}/sources/{source_id}/reviews', response_model=ReviewPage)
    def reviews(scope: Scope, version_id: str, source_id: str, request: Request, offset: int = 0):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            if offset < 0:
                raise HTTPException(422, 'invalid_request')
            source = get_source(session, scope, version_id, source_id)
            query = select(SourceReview).where(SourceReview.source_record_id == source.id)
            return ReviewPage(total=session.scalar(select(func.count()).select_from(query.subquery())), current=source_state(session, source),
                reviews=[ReviewView.model_validate(r) for r in session.scalars(query.order_by(SourceReview.sequence.desc()).offset(offset).limit(20))])

    @app.post('/api/workspaces/{scope}/versions/{version_id}/sources/{source_id}/reviews', response_model=CommandResult)
    def review(scope: Scope, version_id: str, source_id: str, body: ReviewInput, request: Request):
        def perform(session, user):
            source = get_source(session, scope, version_id, source_id)
            item = SourceReview(id=str(uuid4()), source_record_id=source.id, version_id=version_id, scope=scope,
                status=body.status, method=body.method, evidence=body.evidence.model_dump(), conclusion=body.conclusion,
                limitations=body.limitations, contains_simulated=source_is_simulated(session, source), **actor_values(user, scope))
            session.add(item)
            session.flush()
            return dict(executed=True, reason='review_recorded', review_id=item.id)
        return execute(scope, request, 'verify_source', 'review', [version_id, source_id], body, perform)

    @app.post('/api/workspaces/{scope}/submissions', response_model=CommandResult)
    def submit(scope: Scope, body: SubmitInput, request: Request):
        def perform(session, user):
            job, row, gate = candidate_state(session, scope, body.analysis_id, body.sku, body.window)
            previous = session.scalar(select(CandidateSubmission).where(CandidateSubmission.analysis_id == job.id,
                CandidateSubmission.sku == body.sku).order_by(CandidateSubmission.sequence.desc()).limit(1))
            if previous and previous.status == 'pending':
                return dict(executed=False, reason='already_pending', submission_id=previous.id)
            if previous and body.previous_id != previous.id:
                return dict(executed=False, reason='reconsideration_required', submission_id=previous.id)
            if body.previous_id:
                linked = get_submission(session, scope, body.previous_id)
                if linked.sku != body.sku or linked.status == 'pending':
                    raise HTTPException(422, 'invalid_previous_submission')
            if not gate.allowed:
                return dict(executed=False, reason='candidate_blocked', blockers=[b.model_dump() for b in gate.blockers])
            sub = CandidateSubmission(id=str(uuid4()), analysis_id=job.id, version_id=job.version_id, scope=scope,
                sku=body.sku, window=body.window, recommendation_type=row.summary.get('recommendation_type','listed'),
                submitter_id=user.id, created_at=int(time.time()), status='pending', previous_id=body.previous_id,
                contains_simulated='SIMULATED_INPUT' in row.detail['windows'][str(body.window)]['risks'] or
                    any(s.review.contains_simulated for s in gate.current_sources))
            session.add(sub)
            session.flush()
            append_event(session, sub, user, 'submitted', '', gate.current_sources)
            return dict(executed=True, reason='submitted', submission_id=sub.id)
        return execute(scope, request, 'submit', 'submit', [], body, perform)

    @app.post('/api/workspaces/{scope}/submissions/{submission_id}/withdraw', response_model=CommandResult)
    def withdraw(scope: Scope, submission_id: str, body: WithdrawInput, request: Request):
        def perform(session, user):
            sub = get_submission(session, scope, submission_id)
            if sub.submitter_id != user.id:
                raise HTTPException(403, 'withdraw_not_owner')
            if sub.status != 'pending':
                return dict(executed=False, reason='submission_not_pending', submission_id=sub.id)
            sub.status = 'withdrawn'
            append_event(session, sub, user, 'withdrawn', body.reason)
            return dict(executed=True, reason='withdrawn', submission_id=sub.id)
        return execute(scope, request, 'withdraw_own', 'withdraw', submission_id, body, perform)

    @app.post('/api/workspaces/{scope}/submissions/{submission_id}/decide', response_model=CommandResult)
    def decide(scope: Scope, submission_id: str, body: DecisionInput, request: Request):
        def perform(session, user):
            sub = get_submission(session, scope, submission_id)
            if sub.submitter_id == user.id and not (user.is_test_owner and scope == 'test'):
                raise HTTPException(403, 'self_review_forbidden')
            if sub.status != 'pending':
                return dict(executed=False, reason='submission_not_pending', submission_id=sub.id)
            _, _, gate = candidate_state(session, scope, sub.analysis_id, sub.sku, sub.window)
            if not gate.allowed:
                return dict(executed=False, reason='candidate_blocked', submission_id=sub.id, blockers=[b.model_dump() for b in gate.blockers])
            sub.status = body.decision
            append_event(session, sub, user, body.decision, body.reason, gate.current_sources)
            return dict(executed=True, reason=body.decision, submission_id=sub.id)
        return execute(scope, request, 'decide', 'decide', submission_id, body, perform)

    @app.get('/api/workspaces/{scope}/submissions', response_model=SubmissionPage)
    def listing(scope: Scope, request: Request, status: Literal['pending','withdrawn','accepted','rejected'] | None = None, offset: int = 0):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            if offset < 0:
                raise HTTPException(422, 'invalid_request')
            query = select(CandidateSubmission).where(CandidateSubmission.scope == scope)
            if status:
                query = query.where(CandidateSubmission.status == status)
            return SubmissionPage(total=session.scalar(select(func.count()).select_from(query.subquery())), submissions=[submission_view(session,s)
                for s in session.scalars(query.order_by(CandidateSubmission.sequence.desc()).offset(offset).limit(20))])

    @app.get('/api/workspaces/{scope}/submissions/{submission_id}', response_model=SubmissionView)
    def submission(scope: Scope, submission_id: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            return submission_view(session, get_submission(session, scope, submission_id))

    @app.get('/api/workspaces/{scope}/analyses/{analysis_id}/candidates', response_model=CandidateHistory)
    def candidate(scope: Scope, analysis_id: str, sku: str, request: Request, window: int = 30, offset: int = 0):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            if window not in (7,30) or offset < 0:
                raise HTTPException(422, 'invalid_request')
            _, _, gate = candidate_state(session, scope, analysis_id, sku, window)
            query = select(CandidateSubmission).where(CandidateSubmission.scope == scope, CandidateSubmission.sku == sku)
            return CandidateHistory(eligibility=gate, total=session.scalar(select(func.count()).select_from(query.subquery())),
                submissions=[submission_view(session,s) for s in session.scalars(query.order_by(CandidateSubmission.sequence.desc()).offset(offset).limit(20))])
