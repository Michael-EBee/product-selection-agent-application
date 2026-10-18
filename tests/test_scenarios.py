"""Task 07: explicit single-record delay, partial preview and immutable child analyses."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor

import pytest

from selection_agent.samples import sample_data
from tests.test_analysis import worker, context
from tests.test_decisions import prepared, submit_ready, login, review_body
from tests.test_imports import upload, csv_payload, setup
from tests.test_session import PASSWORD
from selection_agent.worker import run_once
from selection_agent.analyses import run_analysis_once
from selection_agent.admin import create_user
from selection_agent.db import Database


ROOT = '/api/workspaces/test/analyses'


def supply_data():
    groups = sample_data(skus=2)
    stock = groups['inventory'][0]
    stock.update(quantity='100', sellable_quantity='0')
    for number, available in [(1, '2026-10-16'), (2, '2026-10-20')]:
        plan = deepcopy(stock)
        plan.update(record_id=f'SIM-PLAN-{number}', record_type='plan', quantity='20', sellable_quantity='',
            stock_ref=stock['record_id'], snapshot_at='', arrival_date=available, available_date=available,
            plan_basis='SIMULATED supply allocation')
        groups['inventory'].append(plan)
    return groups


def scenario(client, aid):
    response = client.get(f'{ROOT}/{aid}/supply-plans', params={'sku':'0001'})
    assert response.status_code == 200, response.text
    plan = next(p for p in response.json() if p['values']['record_id']=='SIM-PLAN-1')
    return {'target_input_id':plan['input_id'], 'original':{'arrival':'2026-10-16','available':'2026-10-16'},
        'proposed':{'arrival':'2026-11-09','available':'2026-11-10'}, 'basis':'SIMULATED delay assumption',
        'nature':'simulated','storage':{'mode':'keep','basis':'SIMULATED daily plan still covers both dates','plans':[]}}


def test_preview_is_single_sku_unranked_and_save_recomputes_full_parent_scope(tmp_path):
    settings, client, reviewer, vid, aid = prepared(tmp_path, supply_data())
    # prepared() intentionally selects one SKU; create the actual two-SKU parent through HTTP.
    parent = client.get(f'{ROOT}/{aid}').json()
    ctx = deepcopy(parent['context'])
    ctx['skus'].append('0002'); ctx['history_sources']['0002']=['SIM-SOURCE']
    aid = client.post(ROOT, json={'version_id':vid,'request_key':'SIM-FULL','context':ctx}).json()['id']
    worker(settings)
    old = client.get(f'{ROOT}/{aid}/sku', params={'sku':'0001'}).json()
    body = scenario(client, aid)
    preview = client.post(f'{ROOT}/{aid}/scenario-preview', json=body)
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p['before']['windows']['30']['sold']['display']=='40.00'
    assert p['after']['windows']['30']['sold']['display']=='29.67'
    assert all(w['rank'] is None for d in [p['before'],p['after']] for w in d['windows'].values())
    assert client.get(ROOT, params={'version_id':vid}).json()['total']==2
    saved = client.post(f'{ROOT}/{aid}/scenarios', json={**body,'request_key':'SIM-SAVE','confirm':True})
    assert saved.status_code == 202, saved.text
    child = saved.json()
    assert child['context']==ctx and child['scenario']['parent_analysis_id']==aid
    assert child['scenario']['target_input_id']==body['target_input_id']
    worker(settings)
    results = client.get(f"{ROOT}/{child['id']}/results").json()
    assert results['total']==2 and results['ranked']==2
    assert [r['sku'] for r in results['results']]==['0002','0001']
    detail = client.get(f"{ROOT}/{child['id']}/sku", params={'sku':'0001'}).json()
    plans = {p['record_id']:p for p in detail['inventory_summary'] if p['record_type']=='plan'}
    assert plans['SIM-PLAN-2']['available_date']=='2026-10-20'
    assert plans['SIM-PLAN-1']['available_date']=='2026-11-10'
    assert client.get(f'{ROOT}/{aid}/sku',params={'sku':'0001'}).json()==old
    replay = client.post(f'{ROOT}/{aid}/scenarios', json={**body,'request_key':'SIM-SAVE','confirm':True})
    assert replay.json()['id']==child['id']


def test_missing_storage_keeps_sales_but_blocks_profit_and_submission(tmp_path):
    settings, client, reviewer, vid, aid = prepared(tmp_path, supply_data())
    body = scenario(client, aid)
    body['storage']={'mode':'unknown','basis':'SIMULATED revised fees unavailable','plans':[]}
    preview = client.post(f'{ROOT}/{aid}/scenario-preview',json=body)
    assert preview.status_code==200,preview.text
    w = preview.json()['after']['windows']['30']
    assert w['sold'] is not None and w['profit'] is None and w['deferred']
    assert 'STORAGE_WINDOW' in w['reasons']
    child = client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-PARTIAL','confirm':True}).json()
    worker(settings)
    gate = client.get(f"{ROOT}/{child['id']}/candidates",params={'sku':'0001'}).json()['eligibility']
    assert not gate['allowed'] and 'candidate_unavailable' in [b['code'] for b in gate['blockers']]


def test_dates_and_storage_require_explicit_confirmation_and_roles(tmp_path):
    _, client, reviewer, _, aid = prepared(tmp_path, supply_data())
    body = scenario(client, aid)
    for change in [{'original':{'arrival':'2026-10-15','available':'2026-10-16'}},
                   {'proposed':{'arrival':'2026-10-25','available':'2026-10-16'}},
                   {'storage':{'mode':'keep','basis':'  ','plans':[]}}, {'price':'99'}]:
        response = client.post(f'{ROOT}/{aid}/scenario-preview',json={**body,**change})
        assert response.status_code in (409,422),response.text
    assert client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-NO-CONFIRM'}).status_code==422
    assert reviewer.post(f'{ROOT}/{aid}/scenario-preview',json=body).status_code==403
    assert reviewer.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-NO','confirm':True}).status_code==403
    assert reviewer.get(f'{ROOT}/{aid}/supply-plans',params={'sku':'0001'}).status_code==200


def test_child_decision_keeps_original_history_and_replaced_storage_provenance(tmp_path):
    settings, client, reviewer, vid, aid = prepared(tmp_path, supply_data())
    original = submit_ready(client,reviewer,vid,aid)
    decided = reviewer.post(f"/api/workspaces/test/submissions/{original['id']}/decide",json={
        'request_key':'SIM-OLD-DECIDE','decision':'accepted','reason':'SIMULATED parent decision'}).json()['submission']
    body = scenario(client,aid)
    source = client.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]
    body['storage']={'mode':'replace','basis':'SIMULATED replacement covers original warehouse', 'plans':[{
        'source_input_id':source['id'],'warehouse_scope':'fba', 'valid_from':'2026-10-16','valid_to':'2026-11-14',
        'aud_amount':'2','nature':'simulated','original_ref':'SIMULATED fee schedule','basis':'SIMULATED AUD per day',
        'tax_basis':'SIMULATED tax included'}]}
    child = client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-NEW-FEES','confirm':True})
    assert child.status_code==202,child.text
    child = child.json(); worker(settings)
    detail = client.get(f"{ROOT}/{child['id']}/sku",params={'sku':'0001'}).json()
    assert detail['windows']['30']['costs']['w']['display']=='60.00'
    assert detail['scenario_assumptions'][0]['storage']['plans'][0]['original_ref']=='SIMULATED fee schedule'
    response = client.post('/api/workspaces/test/submissions',json={'request_key':'SIM-CHILD-SUBMIT',
        'analysis_id':child['id'],'sku':'0001','window':30})
    assert response.status_code==200 and response.json()['executed'],response.text
    sub = response.json()['submission']
    assert sub['analysis_id']==child['id'] and sub['scenario']['parent_analysis_id']==aid
    old = client.get(f"/api/workspaces/test/submissions/{original['id']}").json()
    assert old['analysis_id']==aid and old['events']==decided['events'] and old['candidate']==decided['candidate']
    assert old['status']=='accepted' and old['newer_analyses']


def test_replacement_source_is_reviewed_separately_and_date_only_change_is_independent(tmp_path):
    groups=supply_data()
    groups['sources'].append({**groups['sources'][0],'record_id':'SIM-FEE-ROW','source_id':'SIM-FEE'})
    groups['inventory'][-2]['available_date']='2026-10-20'
    settings,client,reviewer,vid,aid=prepared(tmp_path,groups)
    sources=client.get(f'/api/workspaces/test/versions/{vid}').json()['sources']
    main=next(s for s in sources if s['values']['source_id']=='SIM-SOURCE')
    fee=next(s for s in sources if s['values']['source_id']=='SIM-FEE')
    reviewer.post(f"/api/workspaces/test/versions/{vid}/sources/{main['id']}/reviews",json=review_body())
    body=scenario(client,aid)
    body['original']['available']='2026-10-20'
    body['proposed']={'arrival':'2026-10-18','available':'2026-10-20'}
    body['storage']={'mode':'replace','basis':'SIMULATED storage change','plans':[{
        'source_input_id':fee['id'],'warehouse_scope':'fba','valid_from':'2026-10-16','valid_to':'2026-11-14',
        'aud_amount':'1','nature':'plan','original_ref':'SIMULATED fee document','basis':'SIMULATED AUD/day','tax_basis':'SIMULATED gross'}]}
    preview=client.post(f'{ROOT}/{aid}/scenario-preview',json=body)
    assert preview.status_code==200,preview.text
    plan=next(p for p in preview.json()['after']['inventory_summary'] if p['record_id']=='SIM-PLAN-1')
    assert plan['arrival_date']=='2026-10-18' and plan['available_date']=='2026-10-20'
    child=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-FEE-SOURCE','confirm':True}).json()
    worker(settings)
    gate=client.get(f"{ROOT}/{child['id']}/candidates",params={'sku':'0001'}).json()['eligibility']
    assert not gate['allowed']
    assert [(b['code'],b['source_id']) for b in gate['blockers']]==[('source_unreviewed','SIM-FEE')]
    reviewer.post(f"/api/workspaces/test/versions/{vid}/sources/{fee['id']}/reviews",json=review_body('SIM-FEE-REVIEW'))
    assert client.get(f"{ROOT}/{child['id']}/candidates",params={'sku':'0001'}).json()['eligibility']['allowed']


def test_scenario_chain_retry_and_concurrent_duplicate_save_keep_fixed_changes(tmp_path,monkeypatch):
    settings,client,_,_,aid=prepared(tmp_path,supply_data())
    body=scenario(client,aid)
    other=login(settings,'importer')
    other.post('/api/session/scope',json={'scope':'test'})
    def save(c):
        return c.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-RACE','confirm':True})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(save,[client,other]))
    assert all(r.status_code==202 for r in responses),[(r.status_code,r.text) for r in responses]
    assert responses[0].json()['id']==responses[1].json()['id']
    child=responses[0].json()
    from selection_agent import scenarios
    def failure(*args,**kwargs):
        raise OSError('SIMULATED storage failure')
    with monkeypatch.context() as fault:
        fault.setattr(scenarios,'calculate_scenario',failure)
        assert run_analysis_once(settings)
    assert client.get(f"{ROOT}/{child['id']}").json()['status']=='failed'
    retry=client.post(f"{ROOT}/{child['id']}/retry",json={'request_key':'SIM-SCENARIO-RETRY'}).json()['job']
    assert retry['scenario']==child['scenario']
    worker(settings)
    next_body=deepcopy(body)
    next_body['original']=deepcopy(body['proposed'])
    next_body['proposed']={'arrival':'2026-11-10','available':'2026-11-11T12:00:00+11:00'}
    next_child=client.post(f"{ROOT}/{retry['id']}/scenarios",json={**next_body,'request_key':'SIM-SECOND-DELAY','confirm':True})
    assert next_child.status_code==202,next_child.text
    next_child=next_child.json();worker(settings)
    detail=client.get(f"{ROOT}/{next_child['id']}/sku",params={'sku':'0001'}).json()
    assert len(detail['scenario_assumptions'])==2
    assert next(p for p in detail['supply_dates'] if p['record_id']=='SIM-PLAN-1')['available_day']=='2026-11-12'
    assert next_child['scenario']['parent_analysis_id']==retry['id']
    conflict=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'basis':'DIFFERENT SIM','request_key':'SIM-RACE','confirm':True})
    assert conflict.status_code==409
    base=client.get(f'{ROOT}/{aid}').json()
    assert client.post(ROOT,json={'version_id':base['version_id'],'context':base['context'],'request_key':'SIM-RACE'}).status_code==409


def test_scenario_scope_csrf_and_new_version_do_not_replace_parent(tmp_path):
    settings,client,reviewer,vid,aid=prepared(tmp_path,supply_data())
    body=scenario(client,aid)
    assert client.post(f'{ROOT}/{aid}/scenario-preview',json=body,headers={'X-CSRF-Token':'SIM-WRONG'}).status_code==403
    assert client.post(f'/api/workspaces/formal/analyses/{aid}/scenario-preview',json=body).status_code==409
    newer=upload(client,csv_payload(supply_data()),scope='test');assert run_once(settings)
    assert client.get(f'{ROOT}/{aid}').json()['other_versions']
    ctx=client.get(f'{ROOT}/{aid}').json()['context']
    other=client.post(ROOT,json={'version_id':newer,'context':ctx,'request_key':'SIM-OTHER-VERSION'}).json();worker(settings)
    foreign=client.get(f"{ROOT}/{other['id']}/supply-plans",params={'sku':'0001'}).json()[0]['input_id']
    assert client.post(f'{ROOT}/{aid}/scenario-preview',json={**body,'target_input_id':foreign}).status_code==404
    saved=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-OLD-VERSION','confirm':True})
    assert saved.status_code==202 and saved.json()['version_id']==vid
    duplicate=client.post(f"{ROOT}/{other['id']}/scenarios",json={**body,'target_input_id':foreign,
        'request_key':'SIM-EQUIVALENT-SCENARIO','confirm':True})
    assert duplicate.status_code==202
    worker(settings);worker(settings)
    first=client.get(f"{ROOT}/{saved.json()['id']}").json()
    second=client.get(f"{ROOT}/{duplicate.json()['id']}").json()
    assert first['fingerprint']==second['fingerprint']
    client.post('/api/session/scope',json={'scope':'formal'})
    assert client.get(f'/api/workspaces/formal/analyses/{aid}/supply-plans',params={'sku':'0001'}).status_code==404


@pytest.mark.parametrize('available',['2026-11-10T12:00:00','bad','9999-12-31T23:59:00+11:00'])
def test_bad_or_unsupported_scenario_dates_are_request_errors(tmp_path,available):
    _,client,_,_,aid=prepared(tmp_path,supply_data())
    body=scenario(client,aid);body['proposed']['available']=available
    assert client.post(f'{ROOT}/{aid}/scenario-preview',json=body).status_code==422


@pytest.mark.parametrize('missing_unit',[False,True])
def test_replacing_missing_storage_clears_only_replaced_input_problems(tmp_path,missing_unit):
    groups=supply_data()
    next(c for c in groups['costs'] if c['sku']=='0001' and c['item']=='c_buy')['record_id']='SCENARIO-SIM-PLAN-1-0'
    next(c for c in groups['costs'] if c['sku']=='0001' and c['item']=='w').update(aud_amount='',original_value='')
    if missing_unit:
        next(c for c in groups['costs'] if c['sku']=='0001' and c['item']=='c_buy').update(aud_amount='',original_value='')
    settings,client,_,vid,aid=prepared(tmp_path,groups)
    body=scenario(client,aid)
    source=client.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]
    body['storage']={'mode':'replace','basis':'SIMULATED missing storage now supplied','plans':[{
        'source_input_id':source['id'],'warehouse_scope':'fba','valid_from':'2026-10-16','valid_to':'2026-11-14',
        'aud_amount':'2','nature':'simulated','original_ref':'SIMULATED revised fee sheet',
        'basis':'SIMULATED AUD/day','tax_basis':'SIMULATED gross'}]}
    preview=client.post(f'{ROOT}/{aid}/scenario-preview',json=body)
    assert preview.status_code==200,preview.text
    w=preview.json()['after']['windows']['30']
    assert w['sold']['display']=='29.67'
    assert (w['profit'] is None)==missing_unit and w['deferred']==missing_unit
    assert ('COST_UNKNOWN' in w['reasons'])==missing_unit
    rows=preview.json()['after']['evidence']
    assert len({r['values']['record_id'] for r in rows})==len(rows)
    assert {'c_buy','w'} <= {r['values'].get('item') for r in rows}
    child=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-FIX-STORAGE','confirm':True}).json()
    worker(settings)
    assert client.get(f"{ROOT}/{child['id']}/results").json()['ranked']==(0 if missing_unit else 1)


def test_storage_sources_outside_main_window_do_not_block_that_window(tmp_path):
    groups=supply_data()
    groups['sources'].append({**groups['sources'][0],'record_id':'SIM-LATER-ROW','source_id':'SIM-LATER'})
    settings,client,reviewer,vid,aid=prepared(tmp_path,groups)
    sources=client.get(f'/api/workspaces/test/versions/{vid}').json()['sources']
    main=next(s for s in sources if s['values']['source_id']=='SIM-SOURCE')
    later=next(s for s in sources if s['values']['source_id']=='SIM-LATER')
    reviewer.post(f"/api/workspaces/test/versions/{vid}/sources/{main['id']}/reviews",json=review_body())
    body=scenario(client,aid)
    plan={'source_input_id':main['id'],'warehouse_scope':'fba','valid_from':'2026-10-16','valid_to':'2026-10-22',
        'aud_amount':'1','nature':'plan','original_ref':'SIMULATED first week fee','basis':'SIMULATED AUD/day','tax_basis':'SIMULATED gross'}
    body['storage']={'mode':'replace','basis':'SIMULATED split fee sources','plans':[plan,{**plan,
        'source_input_id':later['id'],'valid_from':'2026-10-23','valid_to':'2026-11-14'}]}
    child=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-WINDOW-FEES','confirm':True}).json();worker(settings)
    path=f"{ROOT}/{child['id']}/candidates"
    assert client.get(path,params={'sku':'0001','window':7}).json()['eligibility']['allowed']
    gate=client.get(path,params={'sku':'0001','window':30}).json()['eligibility']
    assert not gate['allowed'] and gate['blockers'][0]['source_id']=='SIM-LATER'


def test_saleable_instants_cannot_move_earlier_or_only_change_offset_representation(tmp_path):
    settings,client,_,_,aid=prepared(tmp_path,supply_data())
    body=scenario(client,aid)
    body['proposed']={'arrival':'2026-10-18','available':'2026-10-22T23:00:00+11:00'}
    child=client.post(f'{ROOT}/{aid}/scenarios',json={**body,'request_key':'SIM-INSTANT','confirm':True}).json();worker(settings)
    body['original']=body['proposed']
    for proposed in [dict(arrival='2026-10-18',available='2026-10-22T01:00:00+11:00'),
                     dict(arrival='2026-10-18',available='2026-10-22T12:00:00+00:00'),
                     dict(arrival='2026-10-23',available='2026-10-22T23:00:00+11:00')]:
        response=client.post(f"{ROOT}/{child['id']}/scenario-preview",json={**body,'proposed':proposed})
        assert response.status_code==422,response.status_code


@pytest.mark.parametrize('simulated_delay',[False,True])
def test_formal_gate_distinguishes_manual_simulation_from_outside_window_fee_nature(tmp_path,simulated_delay):
    # Constructed metadata exercises formal guards; every value is still a synthetic fixture.
    groups=supply_data()
    for rows in groups.values():
        for row in rows:
            row['nature']='plan' if row.get('record_type')=='plan' else 'actual'
    groups['sources'][0]['declaration']='business'
    settings,client=setup(tmp_path)
    create_user(Database(settings),'formal_reviewer',PASSWORD,'supervisor',['formal'])
    reviewer=login(settings,'formal_reviewer')
    vid=upload(client,csv_payload(groups),scope='formal');assert run_once(settings)
    root='/api/workspaces/formal/analyses'
    aid=client.post(root,json={'version_id':vid,'request_key':'SIM-FORMAL-PARENT','context':context()}).json()['id'];worker(settings)
    plan=client.get(f'{root}/{aid}/supply-plans',params={'sku':'0001'}).json()[0]
    source=client.get(f'/api/workspaces/formal/versions/{vid}').json()['sources'][0]
    review=reviewer.post(f"/api/workspaces/formal/versions/{vid}/sources/{source['id']}/reviews",json=review_body())
    assert review.status_code==200 and review.json()['executed']
    fees={'source_input_id':source['id'],'warehouse_scope':'fba','valid_from':'2026-10-16','valid_to':'2026-10-22',
        'aud_amount':'1','nature':'plan','original_ref':'SIMULATED formal guard fee','basis':'SIMULATED AUD/day','tax_basis':'SIMULATED gross'}
    body={'target_input_id':plan['input_id'],'original':{'arrival':'2026-10-16','available':'2026-10-16'},
        'proposed':{'arrival':'2026-11-09','available':'2026-11-10'},'basis':'SIMULATED formal guard delay',
        'nature':'simulated' if simulated_delay else 'plan','storage':{'mode':'replace','basis':'SIMULATED fee natures',
            'plans':[fees,{**fees,'valid_from':'2026-10-23','valid_to':'2026-11-14','nature':'simulated'}]},
        'request_key':'SIM-FORMAL-CHILD','confirm':True}
    child=client.post(f'{root}/{aid}/scenarios',json=body)
    assert child.status_code==202,child.text
    worker(settings)
    path=f"{root}/{child.json()['id']}/candidates"
    short=client.get(path,params={'sku':'0001','window':7}).json()['eligibility']
    assert short['allowed']==(not simulated_delay),short
    long=client.get(path,params={'sku':'0001','window':30}).json()['eligibility']
    assert not long['allowed'] and 'simulated_formal_forbidden' in [b['code'] for b in long['blockers']]
