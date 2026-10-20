"""Official wire contract tested with an HTTP boundary double; no supplier requests."""
import asyncio
import json

import httpx
import pytest


def simulated_body():
    return {'prompt_version':'selection-explanation-glm-v1','model':'glm-4.7-flash',
        'system':'Explain supplied simulated facts. Return JSON.',
        'summary':{'input_nature':'simulated','language':'en','question':'Explain this fixed profit',
            'sources':[{'evidence_id':'E00001-R00000','type':'simulated','verification':'unreviewed'}],
            'products':[{'display_id':'P00001','title':'SIMULATED product'}],
            'facts':[{'evidence_id':'P00001-W30-profit','value':{'display':'492.00'}}],'history':[]}}


def test_official_request_has_exact_audited_wire_and_structured_answer():
    from selection_agent.ai_provider import GlmFlashProvider
    received=[]
    answer={'text':'Simulated profit is 492.00 AUD.','claims':[{'evidence_id':'P00001-W30-profit',
        'value':{'display':'492.00'}}],'citations':['P00001-W30-profit']}
    def supplier(request):
        received.append(request)
        return httpx.Response(200,json={'model':'glm-4.7-flash','choices':[{
            'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(answer)}}]})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        timeout_seconds=1,http_transport=httpx.MockTransport(supplier))
    body=simulated_body()
    assert asyncio.run(provider.send(body))==answer
    assert provider.usage is None
    assert len(received)==1
    request=received[0]
    assert str(request.url)=='https://open.bigmodel.cn/api/paas/v4/chat/completions'
    assert request.headers['authorization']=='Bearer FAKE_TEST_ONLY'
    assert request.headers['content-type']=='application/json'
    wire=json.loads(request.content)
    assert wire==provider.request_body(body)
    assert wire['model']=='glm-4.7-flash' and wire['stream'] is False
    assert wire['thinking']=={'type':'disabled'}
    assert wire['response_format']=={'type':'json_object'}
    assert wire['max_tokens']==4096 and wire['temperature']==0.2
    assert 'top_p' not in wire
    assert json.loads(wire['messages'][1]['content'])==body['summary']
    assert 'FAKE_TEST_ONLY' not in json.dumps(wire)
    assert not {'tools','tool_choice','web_search'} & wire.keys()


@pytest.mark.parametrize('api_key,enabled',[('FAKE_TEST_ONLY',False),('',True)])
def test_missing_send_permission_or_credential_never_reaches_http(api_key,enabled):
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    received=[]
    provider=GlmFlashProvider(api_key=api_key,send_enabled=enabled,
        http_transport=httpx.MockTransport(lambda r: received.append(r)))
    with pytest.raises(ProviderFailure,match='AI_NOT_CONFIGURED'):
        asyncio.run(provider.send(simulated_body()))
    assert received==[]


@pytest.mark.parametrize('change',[{'model':'another-model'}, {'summary':{'input_nature':'business'}}])
def test_adapter_refuses_other_models_or_non_simulated_inputs(change):
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    received=[]
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r: received.append(r)))
    with pytest.raises(ProviderFailure,match='AI_CONTENT_BLOCKED'):
        asyncio.run(provider.send({**simulated_body(),**change}))
    assert received==[]


@pytest.mark.parametrize('configuration',['missing','legacy-only'])
def test_glm_lane_without_send_configuration_fails_without_a_send_audit(tmp_path,monkeypatch,configuration):
    from dataclasses import replace
    from tests.test_ai import ai_prepared,ask,ROOT
    from tests.test_decisions import login
    from selection_agent.ai_worker import run_ai_once
    settings,_,_,_,aid=ai_prepared(tmp_path)
    settings=replace(settings,ai_mode='glm')
    monkeypatch.delenv('ZAI_API_KEY',raising=False)
    monkeypatch.delenv('SELECTION_AI_ALLOW_SEND',raising=False)
    if configuration=='legacy-only':
        monkeypatch.setenv('SELECTION_AI_API_KEY','FAKE_LEGACY_TEST_ONLY')
        monkeypatch.setenv('SELECTION_AI_ALLOW_SEND','synthetic-only')
    client=login(settings,'importer');client.post('/api/session/scope',json={'scope':'test'})
    original=client.get(f'{ROOT}/analyses/{aid}/results').json()
    request=ask(client,aid).json()
    assert request['status']=='queued' and request['provider_kind']=='glm' and not request['is_simulated']
    assert request['request_body']['model']=='glm-4.7-flash'
    assert request['request_body']['summary']['input_nature']=='simulated'
    assert 'local test double' not in request['request_body']['system']
    assert run_ai_once(settings)
    failed=client.get(f"{ROOT}/ai/requests/{request['id']}").json()
    assert failed['status']=='failed' and failed['failure_code']=='AI_NOT_CONFIGURED'
    assert failed['sent_body'] is None and failed['answer'] is None
    assert client.get(f'{ROOT}/analyses/{aid}/results').json()==original


@pytest.mark.parametrize('status,code,expected',[(401,'1001','AI_AUTH_FAILED'),(403,'1220','AI_AUTH_FAILED'),
    (429,'1302','AI_RATE_LIMIT'),(429,'1113','AI_QUOTA_EXCEEDED'),(429,'1308','AI_QUOTA_EXCEEDED'),
    (429,'1305','AI_NETWORK_ERROR'),(400,'1214','AI_REQUEST_REJECTED'),(400,'1301','AI_CONTENT_BLOCKED'),
    (503,'1234','AI_NETWORK_ERROR'),(302,'','AI_NETWORK_ERROR')])
def test_supplier_errors_are_safe_specific_and_never_automatically_retried(status,code,expected):
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    received=[]
    def supplier(request):
        received.append(request)
        return httpx.Response(status,headers={'Location':'https://example.invalid/redirect'},json={
            'error':{'code':code,'message':'FAKE_TEST_ONLY credential must not enter diagnostics'}})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(supplier))
    with pytest.raises(ProviderFailure) as failure:
        asyncio.run(provider.send(simulated_body()))
    assert failure.value.code==expected
    assert str(failure.value)==expected and len(received)==1


@pytest.mark.parametrize('content,expected',[(json.dumps({'model':'glm-4.7-flash','choices':[{'finish_reason':'stop',
    'message':{'content':json.dumps({'text':'x'*262145,'claims':[],'citations':['P00001']})}}]}).encode(),'AI_INVALID_RESPONSE'),
    (b'{"FAKE_TEST_ONLY":"echoed credential"}','AI_UNSAFE_RESPONSE')],ids=['oversize','credential-echo'])
def test_response_size_and_credential_echo_are_rejected(content,expected):
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,content=content)))
    with pytest.raises(ProviderFailure) as failure:
        asyncio.run(provider.send(simulated_body()))
    assert failure.value.code==expected


def test_json_escaped_credential_echo_is_rejected_after_decoding():
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    content=json.dumps({'text':'FAKE_TEST_ONLY','claims':[],'citations':['P00001']}).replace('FAKE','\\u0046AKE')
    response={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop','message':{'content':content}}]}
    assert 'FAKE_TEST_ONLY' not in json.dumps(response)
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,json=response)))
    with pytest.raises(ProviderFailure,match='AI_UNSAFE_RESPONSE'):
        asyncio.run(provider.send(simulated_body()))


def test_total_deadline_includes_slow_response_body():
    from selection_agent.ai_provider import GlmFlashProvider
    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(100):
                await asyncio.sleep(.01)
                yield b' '
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,timeout_seconds=.04,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,stream=SlowBody())))
    import time
    start=time.monotonic()
    with pytest.raises(TimeoutError):
        asyncio.run(provider.send(simulated_body()))
    assert time.monotonic()-start<.5


def test_http_failure_and_manual_english_retry_keep_exact_audit_and_business_results(tmp_path,monkeypatch):
    from dataclasses import replace
    from tests.test_ai import ai_prepared,ask,ROOT
    from tests.test_decisions import login
    from selection_agent.ai_worker import run_ai_once
    from selection_agent.ai_provider import GlmFlashProvider
    settings,_,_,_,aid=ai_prepared(tmp_path)
    settings=replace(settings,ai_mode='glm')
    client=login(settings,'importer');client.post('/api/session/scope',json={'scope':'test'})
    original=client.get(f'{ROOT}/analyses/{aid}/results').json()
    monkeypatch.setenv('SELECTION_AI_ALLOW_SEND','synthetic-only')
    monkeypatch.setenv('ZAI_API_KEY','FAKE_TEST_ONLY')
    wires=[]
    answer={'text':'For this simulated input, fixed profit is 492.00 AUD.','claims':[
        {'evidence_id':'P00001-W30-profit','value':{'numerator':'492','denominator':'1','display':'492.00','cents':'49200'}}],
        'citations':['P00001-W30-profit']}
    def supplier(request):
        wires.append(json.loads(request.content))
        if len(wires)==1:
            return httpx.Response(429,json={'error':{'code':'1113','message':'FAKE_TEST_ONLY'}})
        return httpx.Response(200,json={'model':'glm-4.7-flash','choices':[{
            'finish_reason':'stop','message':{'content':json.dumps(answer)}}]})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,http_transport=httpx.MockTransport(supplier))
    first=ask(client,aid).json();assert run_ai_once(settings,provider)
    failed=client.get(f"{ROOT}/ai/requests/{first['id']}").json()
    assert failed['failure_code']=='AI_QUOTA_EXCEEDED' and failed['sent_body']==wires[0]
    retry=client.post(f"{ROOT}/ai/requests/{first['id']}/retry",json={'request_key':'SIM-GLM-RETRY','language':'en'}).json()
    assert run_ai_once(settings,provider)
    completed=client.get(f"{ROOT}/ai/requests/{retry['id']}").json()
    assert completed['status']=='completed',completed['failure_code']
    assert completed['answer']==answer and completed['sent_body']==wires[1]
    assert completed['retry_of_id']==first['id'] and completed['evidence_map']==first['evidence_map']
    assert client.get(f"{ROOT}/ai/requests/{first['id']}").json()==failed
    assert client.get(f'{ROOT}/analyses/{aid}/results').json()==original
    assert json.loads(wires[1]['messages'][1]['content'])['language']=='en'
    assert 'FAKE_TEST_ONLY' not in json.dumps(completed,ensure_ascii=False)
    for private in ('FAKE_TEST_ONLY','SIM-SELLER','SIM-SOURCE','importer',aid):
        assert private not in json.dumps(wires)


@pytest.mark.parametrize('kind',['source','row','field','bad-json','list'])
def test_glm_rejects_business_declarations_even_in_test_scope(tmp_path,kind):
    from dataclasses import replace
    from tests.test_decisions import prepared,login
    from tests.test_ai import ask,ROOT
    from selection_agent.samples import sample_data
    groups=sample_data()
    if kind=='source':
        groups['sources'][0]['declaration']='business'
    elif kind=='row':
        groups['sales'][0]['nature']='actual'
    elif kind=='field':
        groups['sales'][0]['field_natures']=json.dumps({'quantity':'actual'})
    else:
        groups['sales'][0]['field_natures']='{bad' if kind=='bad-json' else '[]'
    settings,_,_,_,aid=prepared(tmp_path,groups)
    settings=replace(settings,ai_mode='glm')
    client=login(settings,'importer');client.post('/api/session/scope',json={'scope':'test'})
    response=ask(client,aid)
    assert response.status_code==422 and response.json()['code']=='ai_content_blocked'
    assert client.get(f'{ROOT}/analyses/{aid}/conversation').json()['total']==0


def test_preflight_only_reports_configuration_presence_without_network_or_database(tmp_path,monkeypatch,capsys):
    from selection_agent.cli import main
    monkeypatch.setenv('SELECTION_DATA_DIR',str(tmp_path/'unused'))
    monkeypatch.setenv('SELECTION_AI_MODE','glm')
    monkeypatch.setenv('SELECTION_AI_TIMEOUT_SECONDS','60')
    monkeypatch.setenv('ZAI_API_KEY','FAKE_TEST_ONLY')
    monkeypatch.setenv('SELECTION_AI_ALLOW_SEND','synthetic-only')
    monkeypatch.setattr('sys.argv',['selection-agent','ai-preflight'])
    main()
    output=capsys.readouterr().out
    report=json.loads(output)
    assert report['actual_requests_made']==0 and report['will_send'] is False
    assert report['credential_variable_present'] and report['send_switch_enabled']
    assert report['supplier_access_verified'] is False
    assert report['credential_env']=='ZAI_API_KEY'
    assert report['client_timeout_seconds']==120 and report['deadline_seconds']==60
    assert 'FAKE_TEST_ONLY' not in output and not (tmp_path/'unused').exists()


def test_official_default_http_timeout_is_120_seconds():
    from selection_agent.ai_provider import GlmFlashProvider
    received=[]
    def supplier(request):
        received.append(request)
        return httpx.Response(200,json={'model':'glm-4.7-flash','choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps({'text':'Simulated','claims':[],'citations':['P00001']})}}]})
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,http_transport=httpx.MockTransport(supplier))
    asyncio.run(provider.send(simulated_body()))
    assert received[0].extensions['timeout']=={'connect':120,'read':120,'write':120,'pool':120}


def test_usage_reads_only_safe_token_counts_and_resets_before_another_attempt():
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    response={'model':'glm-4.7-flash','usage':{'prompt_tokens':10,'completion_tokens':4,'total_tokens':14,
        'unknown_field':'SIMULATED private diagnostic'},'choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps({'text':'Simulated','claims':[],'citations':['P00001']})}}]}
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,json=response)))
    asyncio.run(provider.send(simulated_body()))
    assert provider.usage=={'prompt_tokens':10,'completion_tokens':4,'total_tokens':14}
    provider.send_enabled=False
    with pytest.raises(ProviderFailure,match='AI_NOT_CONFIGURED'):
        asyncio.run(provider.send(simulated_body()))
    assert provider.usage is None


def test_client_timeout_does_not_extend_the_project_execution_deadline(tmp_path,monkeypatch):
    from dataclasses import replace
    from tests.test_ai import ai_prepared,ask,ROOT
    from tests.test_decisions import login
    from selection_agent.ai_worker import run_ai_once
    from selection_agent.ai_provider import GlmFlashProvider
    settings,_,_,_,aid=ai_prepared(tmp_path)
    settings=replace(settings,ai_mode='glm',ai_timeout_seconds=.3)
    client=login(settings,'importer');client.post('/api/session/scope',json={'scope':'test'})
    monkeypatch.setenv('SELECTION_AI_ALLOW_SEND','synthetic-only')
    monkeypatch.setenv('ZAI_API_KEY','FAKE_TEST_ONLY')
    received=[]
    async def supplier(request):
        received.append(request)
        await asyncio.sleep(2)
        return httpx.Response(500)
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,http_transport=httpx.MockTransport(supplier))
    request=ask(client,aid).json();assert run_ai_once(settings,provider)
    failed=client.get(f"{ROOT}/ai/requests/{request['id']}").json()
    assert failed['failure_code']=='AI_TIMEOUT' and failed['execution_seconds']<1.5
    assert len(received)==1 and received[0].extensions['timeout']['read']==120


@pytest.mark.parametrize('queued_mode,worker_mode',[('stub','glm'),('glm','stub')])
def test_queued_request_never_switches_provider_when_worker_mode_changes(tmp_path,queued_mode,worker_mode):
    from dataclasses import replace
    from tests.test_ai import ai_prepared,ask,ROOT
    from tests.test_decisions import login
    from selection_agent.ai_worker import run_ai_once
    from selection_agent.ai_provider import LocalTestDouble
    settings,_,_,_,aid=ai_prepared(tmp_path)
    client=login(replace(settings,ai_mode=queued_mode),'importer')
    client.post('/api/session/scope',json={'scope':'test'})
    request=ask(client,aid).json()
    class RecordingDouble(LocalTestDouble):
        sent=False
        async def send(self,body):
            self.sent=True
            return await super().send(body)
    transport=RecordingDouble()
    assert run_ai_once(replace(settings,ai_mode=worker_mode),transport)
    failed=client.get(f"{ROOT}/ai/requests/{request['id']}").json()
    assert failed['failure_code']=='AI_NOT_CONFIGURED' and not transport.sent and failed['sent_body'] is None


@pytest.mark.parametrize('model,reason',[('another-model','stop'),('glm-4.7-flash','length')])
def test_model_substitution_and_truncated_responses_are_not_accepted(model,reason):
    from selection_agent.ai_provider import GlmFlashProvider,ProviderFailure
    response={'model':model,'choices':[{'finish_reason':reason,'message':{'content':json.dumps({
        'text':'Simulated output','claims':[],'citations':['P00001']})}}]}
    provider=GlmFlashProvider(api_key='FAKE_TEST_ONLY',send_enabled=True,
        http_transport=httpx.MockTransport(lambda r:httpx.Response(200,json=response)))
    with pytest.raises(ProviderFailure,match='AI_INVALID_RESPONSE'):
        asyncio.run(provider.send(simulated_body()))
