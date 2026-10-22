"""Synthetic HTTP replies only; no credentials or supplier network access."""
import asyncio
import json

import httpx
import pytest

from selection_agent.ai_provider import GlmFlashProvider, ProviderFailure
from selection_agent.ai_worker import checked_answer
from tests.test_glm_first_call import approved_body


@pytest.mark.parametrize('raw,kind,text_state',[
    (None,'null','not_applicable'),
    ({'claims':[],'citations':['P00001']},'object','missing'),
    ({'text':'  ','claims':[],'citations':['P00001']},'object','blank'),
])
def test_empty_explanation_keeps_safe_shape_diagnostics_without_accepting_it(raw,kind,text_state,capsys):
    response={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop',
        'message':{'content':json.dumps(raw)}}],
        'usage':{'prompt_tokens':1088,'completion_tokens':812,'total_tokens':1900}}
    received=[]
    def supplier(request):
        received.append(request)
        return httpx.Response(200,json=response)
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(supplier))
    body=approved_body()
    decoded=asyncio.run(provider.send(body))
    with pytest.raises(ProviderFailure,match='AI_EMPTY_RESPONSE'):
        checked_answer(decoded,body,set())
    assert provider.response_diagnostics=={'http_status':200,'finish_reason':'stop',
        'answer_kind':kind,'text_state':text_state,'provider_error_code':None}
    assert provider.usage=={'prompt_tokens':1088,'completion_tokens':812,'total_tokens':1900}
    assert len(received)==1 and capsys.readouterr().out==''


def test_new_glm_prompt_explicitly_supplies_required_json_types_without_changing_frozen_body():
    from hashlib import sha256
    from pathlib import Path
    from selection_agent.ai_summary import configure_provider
    frozen=Path('.scratch/selection-agent/first-model-request-10.json')
    before=frozen.read_bytes()
    body=approved_body()
    original_summary=json.dumps(body['summary'],sort_keys=True)
    configure_provider(body,'glm')
    assert body['prompt_version']=='selection-explanation-glm-v2'
    schema=json.loads(body['system'].split('\nOutput JSON Schema:\n')[1])
    assert schema['type']=='object' and schema['additionalProperties'] is False
    assert set(schema['required'])=={'text','claims','citations'}
    assert schema['properties']['text']['type']=='string' and schema['properties']['text']['minLength']==1
    assert schema['properties']['claims']['type']=='array'
    claim=schema['$defs']['AnswerClaim']
    assert set(claim['required'])=={'evidence_id','value'} and claim['additionalProperties'] is False
    assert schema['properties']['citations']['items']['type']=='string'
    assert schema['properties']['citations']['minItems']==1
    assert 'nonblank string in the requested language' in body['system']
    assert json.dumps(body['summary'],sort_keys=True)==original_summary
    assert frozen.read_bytes()==before
    assert sha256(before).hexdigest()=='88d888aa5898667d81368eb42329c5712913e6ad409abd93a3ac1c4f3a596dac'


def test_diagnostics_never_copy_unknown_fields_and_reset_before_a_new_attempt():
    response={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop','message':{'content':json.dumps({
        'text':'SIMULATED supplier text must not be copied into diagnostics',
        'SIMULATED_PRIVATE_FIELD':'SIMULATED private value'})}}]}
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,json=response)))
    asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics=={'http_status':200,'finish_reason':'stop',
        'answer_kind':'object','text_state':'nonblank','provider_error_code':None}
    provider.send_enabled=False
    with pytest.raises(ProviderFailure,match='AI_NOT_CONFIGURED'):
        asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics=={'http_status':None,'finish_reason':None,
        'answer_kind':'unparsed','text_state':'uninspected','provider_error_code':None}


def test_http_200_missing_text_fails_but_manual_valid_retry_preserves_business(tmp_path,monkeypatch):
    from dataclasses import replace
    from tests.test_ai import ai_prepared,ask,ROOT
    from tests.test_decisions import login
    from selection_agent.ai_worker import run_ai_once
    settings,_,_,_,aid=ai_prepared(tmp_path)
    settings=replace(settings,ai_mode='glm')
    client=login(settings,'importer');client.post('/api/session/scope',json={'scope':'test'})
    original=client.get(f'{ROOT}/analyses/{aid}/results').json()
    monkeypatch.setenv('SELECTION_AI_ALLOW_SEND','synthetic-only')
    monkeypatch.setenv('ZAI_API_KEY','FAKE_TEST_ONLY')
    wires=[]
    def supplier(request):
        wire=json.loads(request.content);wires.append(wire)
        summary=json.loads(wire['messages'][1]['content'])
        fact=next(f for f in summary['facts'] if f['metric']=='profit')
        answer={'claims':[{'evidence_id':fact['evidence_id'],'value':fact['value']}],
            'citations':[fact['evidence_id']]}
        if len(wires)==2:
            answer['text']='Simulated profit is 492.00 AUD; sources remain pending.'
        return httpx.Response(200,json={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps(answer)}}]})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,http_transport=httpx.MockTransport(supplier))
    first=ask(client,aid).json();assert run_ai_once(settings,provider)
    failed=client.get(f"{ROOT}/ai/requests/{first['id']}").json()
    assert failed['failure_code']=='AI_EMPTY_RESPONSE' and failed['answer'] is None
    assert len(wires)==1 and provider.response_diagnostics['text_state']=='missing'
    retry=client.post(f"{ROOT}/ai/requests/{first['id']}/retry",json={
        'request_key':'SIM-SCHEMA-MANUAL-RETRY','language':'en'}).json()
    assert retry['request_body']['prompt_version']=='selection-explanation-glm-v2'
    assert run_ai_once(settings,provider)
    completed=client.get(f"{ROOT}/ai/requests/{retry['id']}").json()
    assert completed['status']=='completed' and len(wires)==2
    assert completed['answer']['claims'][0]['value']=={'numerator':'492','denominator':'1','display':'492.00','cents':'49200'}
    assert completed['retry_of_id']==first['id'] and completed['sent_body']==wires[1]
    assert provider.response_diagnostics['text_state']=='nonblank'
    assert client.get(f"{ROOT}/ai/requests/{first['id']}").json()==failed
    assert client.get(f'{ROOT}/analyses/{aid}/results').json()==original


@pytest.mark.parametrize('code,safe_code,expected',[
    ('1302','1302','AI_RATE_LIMIT'),
    ('1305','1305','AI_NETWORK_ERROR'),
    ('1113','1113','AI_QUOTA_EXCEEDED'),
    ('1308','1308','AI_QUOTA_EXCEEDED'),
    ('1315','1315','AI_NETWORK_ERROR'),
    ('SIMULATED_PRIVATE_CODE','unknown','AI_NETWORK_ERROR'),
])
def test_429_keeps_only_allowlisted_business_codes_without_retrying(code,safe_code,expected,capsys):
    received=[]
    def supplier(request):
        received.append(request)
        return httpx.Response(429,json={'error':{'code':code,
            'message':'FAKE_TEST_ONLY and SIMULATED private provider message'}})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(supplier))
    with pytest.raises(ProviderFailure,match=expected):
        asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics['http_status']==429
    assert provider.response_diagnostics.get('provider_error_code')==safe_code
    serialized=json.dumps(provider.response_diagnostics)
    assert 'SIMULATED_PRIVATE_CODE' not in serialized and 'FAKE_TEST_ONLY' not in serialized
    assert 'private provider message' not in serialized
    assert provider.usage is None and len(received)==1
    assert capsys.readouterr().out==''


@pytest.mark.parametrize('content',[
    b'not-json',b'null',b'[]',b'{"error":null}',
    b'{"error":{"code":{"FAKE_TEST_ONLY":"SIMULATED private diagnostic"}}}',
])
def test_429_malformed_or_structured_error_code_is_never_preserved(content):
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(429,content=content)))
    with pytest.raises(ProviderFailure,match='AI_NETWORK_ERROR'):
        asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics=={'http_status':429,'finish_reason':None,
        'answer_kind':'unparsed','text_state':'uninspected','provider_error_code':'unknown'}


def test_429_code_does_not_survive_a_later_successful_attempt():
    responses=[httpx.Response(429,json={'error':{'code':'1305'}}),
        httpx.Response(200,json={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps({'text':'Simulated output','claims':[],
                'citations':['P00001']})}}]})]
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:responses.pop(0)))
    with pytest.raises(ProviderFailure,match='AI_NETWORK_ERROR'):
        asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics['provider_error_code']=='1305' and len(responses)==1
    asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics['http_status']==200
    assert provider.response_diagnostics['provider_error_code'] is None and not responses


@pytest.mark.parametrize('content',[b'x'*262145,b'['*2000+b'0'+b']'*2000],ids=['oversized','deep-json'])
def test_429_stays_unknown_when_body_reading_or_decoding_is_rejected(content):
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(429,content=content)))
    with pytest.raises((ProviderFailure,RecursionError)):
        asyncio.run(provider.send(approved_body()))
    assert provider.response_diagnostics['http_status']==429
    assert provider.response_diagnostics['provider_error_code']=='unknown'
