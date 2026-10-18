"""Separate local AI lane, globally serialized by an OS lock and persistent active-row constraint."""
import asyncio
from contextlib import contextmanager
from copy import deepcopy
import os
import time

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from .ai_provider import GLM_MODEL,GlmFlashProvider,LocalTestDouble,ProviderFailure
from .ai_summary import MODEL_ID,canonical,check_body_text,check_simulated_inputs,private_terms,safe_text
from .ai_types import AiAnswer
from .db import Database
from .models import AiRequest,AnalysisJob


def interrupt_running(session):
    for row in session.scalars(select(AiRequest).where(AiRequest.status=='running')):
        row.status,row.failure_code,row.finished_at='failed','AI_INTERRUPTED',time.time()


def recover_ai(database):
    with database.write() as session:
        interrupt_running(session)


@contextmanager
def ai_lock(settings):
    settings.data_dir.mkdir(parents=True,exist_ok=True)
    with (settings.data_dir/'ai-worker.lock').open('a+b') as handle:
        try:
            if os.name=='nt':
                import msvcrt
                handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        # Closing the handle releases the lock, including on process termination.
        yield True


def checked_answer(raw,body,terms):
    if raw is None or isinstance(raw,dict) and not str(raw.get('text','')).strip():
        raise ProviderFailure('AI_EMPTY_RESPONSE')
    try:
        answer=AiAnswer.model_validate(raw)
    except ValidationError:
        raise ProviderFailure('AI_INVALID_RESPONSE') from None
    summary=body['summary']
    contexts=[summary,*summary['history']]
    facts={f['evidence_id']:f['value'] for h in contexts for f in h['facts']}
    citations=set(facts)|{p['display_id'] for h in contexts for p in h['products']}|{s['evidence_id'] for h in contexts for s in h['sources']}
    citations.add(summary['analysis_display'])
    if (not set(answer.citations)<=citations or any(c.evidence_id not in facts or canonical(c.value)!=canonical(facts[c.evidence_id]) for c in answer.claims)):
        raise ProviderFailure('AI_CONTRADICTION')
    if not safe_text(answer.text,terms):
        raise ProviderFailure('AI_UNSAFE_RESPONSE')
    return answer.model_dump()


def run_ai_once(settings,transport=None):
    with ai_lock(settings) as acquired:
        if not acquired:
            return False
        database=Database(settings)
        try:
            with database.write() as session:
                # A running row with this OS lock now free belongs to an interrupted process.
                interrupt_running(session)
                row=session.scalar(select(AiRequest).where(AiRequest.status=='queued').order_by(AiRequest.sequence).limit(1))
                if row is None:
                    return False
                rid=row.id;row.status='running';row.started_at=time.time();started=time.monotonic()
                body=deepcopy(row.request_body)
                provider_kind=row.provider_kind
                analysis_id=row.analysis_id
                job=session.scalar(select(AnalysisJob).where(AnalysisJob.id==row.analysis_id))
                terms=private_terms(session,job)
            answer=None;failure=None
            try:
                expected_model=GLM_MODEL if settings.ai_mode=='glm' else MODEL_ID
                if settings.ai_mode not in {'stub','glm'} or provider_kind!=settings.ai_mode or body['model']!=expected_model:
                    raise ProviderFailure('AI_NOT_CONFIGURED')
                check_body_text(body,terms)
                if settings.ai_mode=='glm':
                    with database.write() as session:
                        check_simulated_inputs(session,session.scalar(select(AnalysisJob).where(AnalysisJob.id==analysis_id)))
                    allowed=os.environ.get('SELECTION_AI_ALLOW_SEND')=='synthetic-only'
                    key=os.environ.get('SELECTION_AI_API_KEY','') if allowed else ''
                    if not allowed or not key:
                        raise ProviderFailure('AI_NOT_CONFIGURED')
                    provider=transport or GlmFlashProvider(api_key=key,send_enabled=True,
                        timeout_seconds=settings.ai_timeout_seconds)
                else:
                    provider=transport or LocalTestDouble(settings.ai_stub_fault)
                with database.write() as session:
                    row=session.scalar(select(AiRequest).where(AiRequest.id==rid))
                    if row.status!='running':
                        return True
                    row.sent_body=provider.request_body(body)
                remaining=settings.ai_timeout_seconds-(time.monotonic()-started)
                if remaining<=0:
                    raise TimeoutError()
                async def send():
                    return await asyncio.wait_for(provider.send(deepcopy(body)),remaining)
                raw=asyncio.run(send())
                answer=checked_answer(raw,body,terms)
                if time.monotonic()-started>settings.ai_timeout_seconds:
                    raise TimeoutError()
            except TimeoutError:
                failure='AI_TIMEOUT'
            except HTTPException:
                failure='AI_CONTENT_BLOCKED'
            except ProviderFailure as exc:
                allowed={'AI_NOT_CONFIGURED','AI_RATE_LIMIT','AI_AUTH_FAILED','AI_NETWORK_ERROR','AI_EMPTY_RESPONSE',
                    'AI_INVALID_RESPONSE','AI_CONTRADICTION','AI_UNSAFE_RESPONSE','AI_QUOTA_EXCEEDED',
                    'AI_REQUEST_REJECTED','AI_CONTENT_BLOCKED'}
                failure=exc.code if exc.code in allowed else 'AI_NETWORK_ERROR'
            except Exception:
                failure='AI_NETWORK_ERROR'
            finished=time.time()
            with database.write() as session:
                row=session.scalar(select(AiRequest).where(AiRequest.id==rid))
                if row.status=='running':
                    row.status='failed' if failure else 'completed'
                    row.failure_code,row.finished_at,row.answer=failure,finished,None if failure else answer
            return True
        finally:
            database.engine.dispose()


def serve_ai(settings,once=False):
    while True:
        worked=run_ai_once(settings)
        if once:
            return
        if not worked:
            time.sleep(.25)
