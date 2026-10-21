"""One approved wire body and one HTTP attempt, using only an in-memory supplier."""
import asyncio
import json
from pathlib import Path

import httpx
import pytest

from selection_agent.ai_provider import ProviderFailure

ROOT = Path(__file__).resolve().parents[1]


def approved_body():
    wire = json.loads((ROOT / '.scratch/selection-agent/first-model-request-10.json').read_text(encoding='utf-8'))
    return {'model': wire['model'], 'system': wire['messages'][0]['content'],
            'summary': json.loads(wire['messages'][1]['content'])}


def test_frozen_call_blocks_changed_body_and_second_attempt():
    from tools.glm_first_call import FrozenCallProvider
    requests = []
    def supplier(request):
        requests.append(request)
        return httpx.Response(200, json={'model': 'glm-4.7-flash', 'choices': [{
            'finish_reason': 'stop', 'message': {'content': '{"text":"Simulated profit is 492.00 AUD."}'}}]})
    provider = FrozenCallProvider(api_key='FAKE_TEST_ONLY', send_enabled=True,
                                  http_transport=httpx.MockTransport(supplier))
    body = approved_body()
    changed = approved_body()
    changed['summary']['question'] = 'An unapproved question'
    with pytest.raises(ProviderFailure, match='AI_CONTENT_BLOCKED'):
        provider.request_body(changed)
    assert requests == []
    assert asyncio.run(provider.send(body)) == {'text': 'Simulated profit is 492.00 AUD.'}
    with pytest.raises(ProviderFailure, match='AI_CONTENT_BLOCKED'):
        asyncio.run(provider.send(body))
    assert len(requests) == 1
