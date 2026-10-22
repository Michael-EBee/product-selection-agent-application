"""Local maintenance for the single approved synthetic request; no secret output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from selection_agent.ai_provider import GLM_ENDPOINT, GlmFlashProvider, ProviderFailure
from selection_agent.ai_summary import check_simulated_inputs
from selection_agent.ai_worker import run_ai_once
from selection_agent.config import Settings
from selection_agent.db import Database
from selection_agent.models import AiRequest, AnalysisJob

DATA_DIRECTORY = ROOT / 'runtime/task10-first-call-bccf1ec0c5d3'
REQUEST_ID = '5560c7e5-f81a-4a8f-92a7-4e67a1f2dfd5'
BODY_SHA256 = '88d888aa5898667d81368eb42329c5712913e6ad409abd93a3ac1c4f3a596dac'
BUSINESS_FINGERPRINT = 'e66621765c6d49b5a7542e770e1d0f70b4d9a157f969785d988992e3c59b317a'


class FrozenCallProvider(GlmFlashProvider):
    attempted = False

    def request_body(self, body):
        wire = super().request_body(body)
        encoded = httpx.Request('POST', GLM_ENDPOINT, json=wire).content
        if hashlib.sha256(encoded).hexdigest() != BODY_SHA256:
            raise ProviderFailure('AI_CONTENT_BLOCKED')
        return wire

    async def send(self, body):
        if self.attempted:
            raise ProviderFailure('AI_CONTENT_BLOCKED')
        self.attempted = True
        return await super().send(body)


def check_candidate(settings):
    if settings.data_dir.resolve() != DATA_DIRECTORY.resolve() or not settings.database_path.is_file():
        raise ValueError('Candidate unavailable')
    frozen = ROOT / '.scratch/selection-agent/first-model-request-10.json'
    if hashlib.sha256(frozen.read_bytes()).hexdigest() != BODY_SHA256:
        raise ValueError('Candidate changed')
    database = Database(settings)
    try:
        with Session(database.engine) as session:
            rows = list(session.scalars(select(AiRequest)))
            if len(rows) != 1:
                raise ValueError('Queue changed')
            row = rows[0]
            if (row.id != REQUEST_ID or row.status != 'queued' or row.sent_body is not None
                    or row.answer is not None or row.provider_kind != 'glm'):
                raise ValueError('Queue unavailable')
            job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == row.analysis_id))
            if job is None or job.fingerprint != BUSINESS_FINGERPRINT:
                raise ValueError('Analysis changed')
            check_simulated_inputs(session, job)
            FrozenCallProvider(api_key='').request_body(row.request_body)
    finally:
        database.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    result = {'status': 'candidate_blocked', 'request_id': REQUEST_ID, 'attempts': 0}
    code = 2
    try:
        settings = Settings(data_dir=DATA_DIRECTORY, ai_mode='glm')
        check_candidate(settings)
        result['status'] = 'ready'
        code = 0
        if args.run:
            if os.environ.get('SELECTION_AI_ALLOW_SEND') != 'synthetic-only' or not os.environ.get('ZAI_API_KEY'):
                raise ValueError('Credential not configured')
            provider = FrozenCallProvider(api_key=os.environ['ZAI_API_KEY'], send_enabled=True)
            worked = run_ai_once(settings, provider)
            result['attempts'] = int(provider.attempted)
            database = Database(settings)
            try:
                with Session(database.engine) as session:
                    row = session.scalar(select(AiRequest).where(AiRequest.id == REQUEST_ID))
                    result['status'] = 'completed' if worked and row.status == 'completed' else 'not_completed'
                    if provider.usage is not None:
                        result['usage'] = provider.usage
                    if provider.response_diagnostics is not None:
                        result['response_diagnostics'] = provider.response_diagnostics
            finally:
                database.engine.dispose()
            code = 0 if result['status'] == 'completed' else 1
    except Exception:
        # Never relay exceptions or provider messages from a credential-bearing process.
        result['status'] = 'setup_or_candidate_blocked'
        code = 2
    if args.run:
        (DATA_DIRECTORY / 'secure-call-result.json').write_text(json.dumps(result) + '\n', encoding='utf-8')
    print(json.dumps(result))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
