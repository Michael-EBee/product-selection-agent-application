"""Task 09: frozen independent examples and joined public HTTP workflows, synthetic only."""
import hashlib
import json
import csv
from dataclasses import replace
from pathlib import Path

import pytest

from selection_agent.admin import create_user
from selection_agent.ai_worker import run_ai_once
from selection_agent.db import Database
from selection_agent.worker import run_once
from tests.test_ai import ask
from tests.test_analysis import context,worker
from tests.test_decisions import login,review_all,review_body
from tests.test_imports import setup,upload
from tests.test_scenarios import scenario
from tests.test_session import PASSWORD

FIXTURES=Path(__file__).resolve().parents[1]/'templates/acceptance-v1'
ROOT='/api/workspaces/test'


def frozen_files(name,kind='csv'):
    folder=FIXTURES/name
    if kind=='xlsx':
        return [('simulated.xlsx','workbook',(folder/'simulated.xlsx').read_bytes())]
    return [(p.name,p.stem,p.read_bytes()) for p in sorted(folder.glob('*.csv'))]


def test_frozen_acceptance_artifacts_match_recorded_hashes_and_workload():
    manifest=json.loads((FIXTURES/'manifest.json').read_text(encoding='utf-8'))
    for name,fixture in manifest['fixtures'].items():
        assert set(fixture['files'])=={p.name for p in (FIXTURES/name).iterdir()}
        for filename,record in fixture['files'].items():
            data=(FIXTURES/name/filename).read_bytes()
            assert len(data)==record['bytes'] and hashlib.sha256(data).hexdigest()==record['sha256']
        groups={}
        for path in sorted((FIXTURES/name).glob('*.csv')):
            with path.open(encoding='utf-8',newline='') as stream:
                groups[path.stem]=list(csv.DictReader(stream))
        assert {group:len(rows) for group,rows in groups.items()}==fixture['counts']
        canonical=json.dumps(groups,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        assert hashlib.sha256(canonical).hexdigest()==fixture['business_input_sha256']
    assert manifest['fixtures']['load-100']['counts']=={'products':100,'sales':9000,'inventory':1000,'costs':800,'sources':1}
    assert manifest['fixtures']['batch-101']['counts']['products']==101


@pytest.mark.parametrize('kind',['csv','xlsx'])
def test_frozen_prd_literals_survive_each_actual_import_format(tmp_path,kind):
    settings,client=setup(tmp_path)
    client.post('/api/session/scope',json={'scope':'test'})
    vid=upload(client,frozen_files('hand-calculated',kind),scope='test')
    assert run_once(settings)
    job=client.post(f'{ROOT}/analyses',json={'version_id':vid,'request_key':'SIM-FROZEN-PRD',
        'context':context(['A','B','C','D','I','J'])}).json()
    worker(settings)
    expected=json.loads((FIXTURES/'manifest.json').read_text(encoding='utf-8'))['hand_expected']
    for sku,windows in expected.items():
        detail=client.get(f"{ROOT}/analyses/{job['id']}/sku",params={'sku':sku}).json()
        for window,values in zip(['7','30'],windows):
            w=detail['windows'][window]
            assert [w['sold']['display'],w['costs']['w']['display'],w['profit']['display']]==values


@pytest.mark.parametrize('kind',['csv','xlsx'])
def test_frozen_day_and_intraday_boundaries_survive_each_import_format(tmp_path,kind):
    settings,client=setup(tmp_path)
    client.post('/api/session/scope',json={'scope':'test'})
    vid=upload(client,frozen_files('boundaries-v2',kind),scope='test',contract_version='selection-input-v2')
    assert run_once(settings)
    expected=json.loads((FIXTURES/'manifest.json').read_text(encoding='utf-8'))['boundary_expected']
    response=client.post(f'{ROOT}/analyses',json={'version_id':vid,'request_key':'SIM-FROZEN-BOUNDARY','context':context(list(expected))})
    assert response.status_code==202,response.text
    worker(settings)
    for sku,values in expected.items():
        detail=client.get(f"{ROOT}/analyses/{response.json()['id']}/sku",params={'sku':sku}).json()
        assert [detail['windows'][w]['sold']['display'] for w in ['7','30']]==values


def test_frozen_101_sku_sample_completes_two_batches_and_all_fixed_ranks(tmp_path):
    settings,client=setup(tmp_path)
    client.post('/api/session/scope',json={'scope':'test'})
    vid=upload(client,frozen_files('batch-101'),scope='test');assert run_once(settings)
    skus=[f'{n:04}' for n in range(1,102)]
    job=client.post(f'{ROOT}/analyses',json={'version_id':vid,'request_key':'SIM-FROZEN-101','context':context(skus)}).json()
    worker(settings)
    path=f"{ROOT}/analyses/{job['id']}";state=client.get(path).json()
    assert state['status']=='completed' and state['completed_skus']==101
    assert [b['sku_count'] for b in state['batches']]==[100,1]
    rows=[]
    for offset in range(0,101,20):
        rows+=client.get(path+'/results',params={'offset':offset}).json()['results']
    assert [r['sku'] for r in rows]==skus
    assert [r['windows']['30']['rank'] for r in rows]==list(range(1,102))


def test_delay_and_separate_conversations_remain_usable_while_ai_is_unconfigured(tmp_path):
    settings,selector=setup(tmp_path,ai_mode='stub')
    selector.post('/api/session/scope',json={'scope':'test'})
    create_user(Database(settings),'reviewer',PASSWORD,'supervisor',['test'])
    reviewer=login(settings,'reviewer')
    vid=upload(selector,frozen_files('joint-flow'),scope='test');assert run_once(settings)
    ctx=context(['0001','0002'])
    ctx['history_sources']['0002']=['SIM-US']
    ctx['assumptions']={'0002':{'value':'0.5','basis':'SIMULATED cross-market factor','nature':'simulated'}}
    response=selector.post(f'{ROOT}/analyses',json={'version_id':vid,'request_key':'SIM-JOIN-PARENT','context':ctx})
    assert response.status_code==202,response.text
    parent=response.json()
    worker(settings)
    aid=parent['id'];base=f'{ROOT}/analyses/{aid}'
    fixed=selector.get(base+'/sku',params={'sku':'0001'}).json()
    assert fixed['windows']['30']['sold']['display']=='40.00'
    first=ask(selector,aid).json();assert run_ai_once(settings)
    original=selector.get(f"{ROOT}/ai/requests/{first['id']}").json()
    disabled=replace(settings,ai_mode='disabled')
    offline=login(disabled,'importer');offline.post('/api/session/scope',json={'scope':'test'})
    body=scenario(offline,aid)
    child_response=offline.post(base+'/scenarios',json={**body,'request_key':'SIM-JOIN-CHILD','confirm':True})
    assert child_response.status_code==202,child_response.text
    child=child_response.json();worker(settings)
    child_path=f"{ROOT}/analyses/{child['id']}"
    assert offline.get(child_path+'/conversation').json()['total']==0
    assert ask(offline,child['id'],'SIM-CROSS-PARENT',history_ids=[first['id']]).status_code==422
    failed=ask(offline,child['id'],'SIM-CHILD-OFFLINE').json()
    assert failed['failure_code']=='AI_NOT_CONFIGURED' and failed['answer'] is None
    detail=offline.get(child_path+'/sku',params={'sku':'0001'}).json()
    assert detail['windows']['30']['sold']['display']=='29.67'
    assert detail['windows']['30']['profit']['display']=='237.00'
    assert offline.get(base+'/sku',params={'sku':'0001'}).json()==fixed
    for kind in ['listed','new']:
        page=offline.get(child_path+'/results',params={'kind':kind,'window':30}).json()
        assert page['total']==page['ranked']==1
    other=offline.get(child_path+'/sku',params={'sku':'0002'}).json()
    assert other['title']=='0002'
    assert other['windows']['30']['sold']['display']=='46.00' and other['windows']['30']['profit']['display']=='384.00'
    assert other['windows']['7']['deferred'] and other['windows']['7']['profit']['display']=='-7.00'
    review_all(reviewer,vid)
    sub=offline.post(f'{ROOT}/submissions',json={'request_key':'SIM-JOIN-SUBMIT','analysis_id':child['id'],
        'sku':'0001','window':30,'previous_id':None}).json()
    assert sub['executed'],sub
    sid=sub['submission']['id'];subpath=f'{ROOT}/submissions/{sid}'
    decision=reviewer.post(subpath+'/decide',json={'request_key':'SIM-JOIN-DECIDE','decision':'accepted','reason':'SIMULATED independent review during AI outage'}).json()
    assert decision['executed']
    accepted=offline.get(subpath).json()
    assert [e['actor_name'] for e in accepted['events']]==['importer','reviewer']
    retry=selector.post(f"{ROOT}/ai/requests/{failed['id']}/retry",json={'request_key':'SIM-CHILD-RECOVER','language':'en'}).json()
    assert retry['analysis_id']==child['id'] and retry['retry_of_id']==failed['id']
    assert run_ai_once(settings)
    reply=selector.get(f"{ROOT}/ai/requests/{retry['id']}").json()
    assert reply['status']=='completed' and reply['answer']['text'].startswith('SIMULATED REPLY')
    assert reply['request_body']['summary']['history']==[]
    assert selector.get(f"{ROOT}/ai/requests/{first['id']}").json()==original
    assert selector.get(child_path+'/conversation').json()['total']==2
    assert selector.get(base+'/conversation').json()['total']==1
    assert selector.get(subpath).json()['events']==accepted['events']
    changed=selector.post(f'{ROOT}/versions/{vid}/context-checks',json={**ctx,'evaluation_date':'2026-10-17'}).json()
    assert {'HISTORY_INCOMPLETE','STARTING_STOCK','COST_WINDOW'}<={i['code'] for i in changed['issues']}
    newer=upload(selector,frozen_files('joint-flow'),scope='test');assert run_once(settings)
    source=selector.get(f'{ROOT}/versions/{vid}').json()['sources'][0]
    assert reviewer.post(f"{ROOT}/versions/{vid}/sources/{source['id']}/reviews",json=review_body('SIM-JOIN-LATE','conflict')).json()['executed']
    history=selector.get(subpath).json()
    assert newer!=vid and history['other_versions'] and history['status']=='accepted'
    assert all(history[k]==accepted[k] for k in ['candidate','events','analysis_id','version_id'])
