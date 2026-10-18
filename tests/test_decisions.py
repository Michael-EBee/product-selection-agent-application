"""Task 05: two actual sessions, immutable synthetic inputs and scoped commands."""
from fastapi.testclient import TestClient
import pytest

from selection_agent.app import create_app
from selection_agent.admin import create_user
from selection_agent.db import Database
from selection_agent.samples import sample_data
from selection_agent.worker import run_once
from tests.test_imports import setup, upload, csv_payload
from tests.test_analysis import context, worker
from tests.test_session import ORIGIN, PASSWORD


def login(settings, name):
    client=TestClient(create_app(settings),base_url=ORIGIN)
    identity=client.post('/api/session/login',json={'username':name,'password':PASSWORD},headers={'Origin':ORIGIN}).json()
    client.headers.update({'Origin':ORIGIN,'X-CSRF-Token':identity['csrf_token']})
    return client


def prepared(tmp_path, groups=None):
    settings, selector=setup(tmp_path)
    selector.post('/api/session/scope',json={'scope':'test'})
    create_user(Database(settings),'reviewer',PASSWORD,'supervisor',['test'])
    reviewer=login(settings,'reviewer')
    vid=upload(selector,csv_payload(groups or sample_data()),scope='test')
    assert run_once(settings)
    job=selector.post('/api/workspaces/test/analyses',json={'version_id':vid,'request_key':'SIM-ANALYSIS','context':context()}).json()
    worker(settings)
    return settings,selector,reviewer,vid,job['id']


def review_body(key='SIM-REVIEW',status='reviewed'):
    return {'request_key':key,'status':status,'method':'SIMULATED manual comparison',
        'evidence':{'materials':'SIMULATED original records','scope':'SIM-SELLER / Amazon_AU / dates',
            'mapping':'SIMULATED record to SKU and template mapping','natures':'Synthetic facts and planned dates remain distinct',
            'issues':'SIMULATED no unresolved critical discrepancy'},
        'conclusion':'SIMULATED exercise only','limitations':'No real-source verification; test scope only'}


def review_all(client, vid):
    version=client.get(f'/api/workspaces/test/versions/{vid}').json()
    for source in version['sources']:
        response=client.post(f"/api/workspaces/test/versions/{vid}/sources/{source['id']}/reviews",json=review_body('SIM-'+source['id']))
        assert response.status_code==200,response.text
        assert response.json()['executed']


def test_review_submit_decide_roundtrip_with_two_ordinary_roles(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    body={'request_key':'SIM-SUBMIT','analysis_id':aid,'sku':'0001','window':30,'previous_id':None}
    blocked=selector.post('/api/workspaces/test/submissions',json=body)
    assert blocked.status_code==200,blocked.text
    assert not blocked.json()['executed'] and blocked.json()['reason']=='candidate_blocked'
    assert blocked.json()['blockers'][0]['code']=='source_unreviewed'
    review_all(reviewer,vid)
    version=selector.get(f'/api/workspaces/test/versions/{vid}').json()
    assert version['sources'][0]['verification']=='reviewed'
    response=selector.post('/api/workspaces/test/submissions',json={**body,'request_key':'SIM-SUBMIT-READY'})
    assert response.status_code==200,response.text
    submission=response.json()['submission']
    assert response.json()['executed'] and submission['status']=='pending'
    assert submission['analysis_id']==aid and submission['version_id']==vid and submission['window']==30
    decided=reviewer.post(f"/api/workspaces/test/submissions/{submission['id']}/decide",
        json={'request_key':'SIM-ACCEPT','decision':'accepted','reason':'SIMULATED reviewed both windows'})
    assert decided.status_code==200,decided.text
    result=decided.json()['submission']
    assert decided.json()['executed'] and result['status']=='accepted'
    assert [e['kind'] for e in result['events']]==['submitted','accepted']
    assert [e['actor_name'] for e in result['events']]==['importer','reviewer']
    assert result['events'][0]['reviews'] and result['events'][1]['reviews']
    assert result['test_exercise'] and result['contains_simulated']
    assert result['candidate']['windows']['30']['profit']['display']=='492.00'


def submit_ready(selector, reviewer, vid, aid, key='SIM-SUBMIT-READY', previous=None, window=30):
    review_all(reviewer,vid)
    response=selector.post('/api/workspaces/test/submissions',json={'request_key':key,'analysis_id':aid,'sku':'0001','window':window,'previous_id':previous})
    assert response.status_code==200,response.text
    assert response.json()['executed'],response.json()
    return response.json()['submission']


def test_review_evidence_is_required_append_only_and_not_inherited_by_upload(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    source=selector.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]
    path=f"/api/workspaces/test/versions/{vid}/sources/{source['id']}/reviews"
    for bad in [dict(review_body(),method=' \t'),dict(review_body(),evidence={**review_body()['evidence'],'mapping':'\n'})]:
        assert reviewer.post(path,json=bad).status_code==422
    assert selector.post(path,json=review_body()).status_code==403
    first=reviewer.post(path,json=review_body()).json()['review']
    conflict=reviewer.post(path,json=review_body('SIM-CONFLICT','conflict')).json()['review']
    history=selector.get(path).json()
    assert history['total']==2 and history['current']['status']=='conflict'
    assert [r['id'] for r in history['reviews']]==[conflict['id'],first['id']]
    assert history['reviews'][1]['status']=='reviewed' and first['contains_simulated']
    replay=reviewer.post(path,json=review_body()).json()
    assert not replay['executed'] and replay['reason']=='replayed'
    assert replay['current_source']['status']=='conflict'
    second=upload(selector,csv_payload(sample_data()),scope='test')
    assert run_once(settings)
    assert selector.get(f'/api/workspaces/test/versions/{second}').json()['sources'][0]['verification']=='pending'
    assert selector.get(path).json()['total']==2


def test_duplicate_submit_is_single_across_windows_and_decision_replay_returns_current_state(tmp_path):
    _,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    same={'request_key':'SIM-SUBMIT-READY','analysis_id':aid,'sku':'0001','window':30,'previous_id':None}
    assert selector.post('/api/workspaces/test/submissions',json=same).json()['reason']=='replayed'
    assert selector.post('/api/workspaces/test/submissions',json={**same,'window':7}).status_code==409
    other=selector.post('/api/workspaces/test/submissions',json={**same,'request_key':'SIM-OTHER-WINDOW','window':7}).json()
    assert not other['executed'] and other['reason']=='already_pending' and other['submission']['id']==sub['id']
    path=f"/api/workspaces/test/submissions/{sub['id']}"
    command={'request_key':'SIM-DECIDE','decision':'rejected','reason':'SIMULATED insufficient business case'}
    for reason in ('',' \t\n'):
        assert reviewer.post(path+'/decide',json={**command,'reason':reason}).status_code==422
    assert selector.post(path+'/decide',json=command).status_code==403
    assert reviewer.post(path+'/decide',json=command).json()['executed']
    retry=reviewer.post(path+'/decide',json=command).json()
    assert not retry['executed'] and retry['submission']['status']=='rejected'
    assert len(retry['submission']['events'])==2
    already=reviewer.post(path+'/decide',json={**command,'request_key':'SIM-LATER','decision':'accepted'}).json()
    assert not already['executed'] and already['reason']=='submission_not_pending'
    assert len(selector.get('/api/workspaces/test/submissions').json()['submissions'])==1


def test_withdraw_reconsider_and_later_conflict_preserve_frozen_history(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    create_user(Database(settings),'other_selector',PASSWORD,'selector',['test'])
    other=login(settings,'other_selector')
    path=f"/api/workspaces/test/submissions/{sub['id']}"
    assert other.post(path+'/withdraw',json={'request_key':'SIM-NOT-MINE'}).status_code==403
    assert selector.post(path+'/withdraw',json={'request_key':'SIM-WITHDRAW'}).json()['submission']['status']=='withdrawn'
    body={'request_key':'SIM-NEW','analysis_id':aid,'sku':'0001','window':7,'previous_id':None}
    need=selector.post('/api/workspaces/test/submissions',json=body).json()
    assert need['reason']=='reconsideration_required' and not need['executed']
    next_sub=selector.post('/api/workspaces/test/submissions',json={**body,'request_key':'SIM-LINKED','previous_id':sub['id']}).json()['submission']
    next_path=f"/api/workspaces/test/submissions/{next_sub['id']}"
    assert next_sub['previous_id']==sub['id']
    decision={'request_key':'SIM-ACCEPT','decision':'accepted','reason':'SIMULATED reconsidered'}
    assert reviewer.post(next_path+'/decide',json=decision).json()['executed']
    source=selector.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]
    reviewer.post(f"/api/workspaces/test/versions/{vid}/sources/{source['id']}/reviews",json=review_body('SIM-LATE-CONFLICT','conflict'))
    history=selector.get(next_path).json()
    assert history['status']=='accepted' and not history['eligibility']['allowed']
    assert history['events'][0]['reviews'][0]['status']==history['events'][1]['reviews'][0]['status']=='reviewed'
    assert history['eligibility']['current_sources'][0]['status']=='conflict'
    blocked=selector.post('/api/workspaces/test/submissions',json={**body,'request_key':'SIM-CONFLICT-RESUBMIT','previous_id':next_sub['id']}).json()
    assert not blocked['executed'] and blocked['reason']=='candidate_blocked'
    newer=upload(selector,csv_payload(sample_data()),scope='test')
    assert run_once(settings)
    old=selector.get(next_path).json()
    assert old['version_id']==vid and old['analysis_id']==aid and old['other_versions']
    assert old['candidate']['windows']['30']['profit']['display']=='492.00'
    assert newer!=vid


def test_only_used_sources_for_the_selected_window_gate_submission(tmp_path):
    groups=sample_data()
    other={**groups['sources'][0],'record_id':'SIM-PLAN-SOURCE-ROW','source_id':'SIM-PLAN-SOURCE'}
    groups['sources'].append(other)
    stock=groups['inventory'][0]
    groups['inventory'].append({**stock,'record_id':'SIM-DAY8-PLAN','source_id':'SIM-PLAN-SOURCE','record_type':'plan',
        'quantity':'10','stock_ref':stock['record_id'],'available_date':'2026-10-23','plan_basis':'SIMULATED day 8'})
    _,selector,reviewer,vid,aid=prepared(tmp_path,groups)
    sources=selector.get(f'/api/workspaces/test/versions/{vid}').json()['sources']
    used=next(s for s in sources if s['values']['source_id']=='SIM-SOURCE')
    reviewer.post(f"/api/workspaces/test/versions/{vid}/sources/{used['id']}/reviews",json=review_body())
    body={'request_key':'SIM-7','analysis_id':aid,'sku':'0001','window':7,'previous_id':None}
    seven=selector.post('/api/workspaces/test/submissions',json=body).json()
    assert seven['executed'],seven
    sub=seven['submission']
    assert len(sub['events'][0]['reviews'])==1
    selector.post(f"/api/workspaces/test/submissions/{sub['id']}/withdraw",json={'request_key':'SIM-WITHDRAW'})
    thirty=selector.post('/api/workspaces/test/submissions',json={**body,'request_key':'SIM-30','window':30,'previous_id':sub['id']}).json()
    assert not thirty['executed'] and any(b['source_id']=='SIM-PLAN-SOURCE' for b in thirty['blockers'])


def test_incomplete_analysis_and_zero_supply_main_window_are_not_submittable(tmp_path):
    from tests.test_new_listings import mixed_inputs,factor
    settings,selector=setup(tmp_path)
    selector.post('/api/session/scope',json={'scope':'test'})
    create_user(Database(settings),'reviewer',PASSWORD,'supervisor',['test'])
    reviewer=login(settings,'reviewer')
    groups=mixed_inputs()
    groups['inventory'][-1]['available_date']='2026-10-23'
    vid=upload(selector,csv_payload(groups),scope='test')
    assert run_once(settings)
    ctx=context(['0002'])
    ctx['history_sources']['0002']=['SIM-US']
    ctx['assumptions']={'0002':factor()}
    job=selector.post('/api/workspaces/test/analyses',json={'version_id':vid,'request_key':'SIM-QUEUED','context':ctx}).json()
    body={'request_key':'SIM-PARTIAL','analysis_id':job['id'],'sku':'0002','window':30,'previous_id':None}
    assert selector.post('/api/workspaces/test/submissions',json=body).json()['blockers'][0]['code']=='analysis_incomplete'
    worker(settings)
    review_all(reviewer,vid)
    seven=selector.post('/api/workspaces/test/submissions',json={**body,'window':7,'request_key':'SIM-ZERO-SUPPLY'}).json()
    assert not seven['executed'] and any(b['code']=='candidate_unavailable' for b in seven['blockers'])
    assert selector.post('/api/workspaces/test/submissions',json={**body,'request_key':'SIM-READY-30'}).json()['executed']


def test_role_change_does_not_allow_reviewing_ones_own_past_submission(tmp_path):
    from selection_agent.admin import configure_user
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    configure_user(Database(settings),'importer','supervisor',['formal','test'],False,False)
    changed=login(settings,'importer')
    changed.post('/api/session/scope',json={'scope':'test'})
    response=changed.post(f"/api/workspaces/test/submissions/{sub['id']}/decide",
        json={'request_key':'SIM-SELF','decision':'accepted','reason':'SIMULATED role changed'})
    assert response.status_code==403 and response.json()['code']=='self_review_forbidden'
    assert reviewer.get(f"/api/workspaces/test/submissions/{sub['id']}").json()['status']=='pending'


def test_test_owner_can_self_review_only_in_test_and_simulation_never_becomes_formal(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    create_user(Database(settings),'test_owner',PASSWORD,'selector',['formal','test'],is_test_owner=True)
    owner=login(settings,'test_owner')
    owner.post('/api/session/scope',json={'scope':'test'})
    review_all(owner,vid)
    sub=owner.post('/api/workspaces/test/submissions',json={'request_key':'SIM-OWNER-SUBMIT','analysis_id':aid,'sku':'0001','window':30}).json()['submission']
    result=owner.post(f"/api/workspaces/test/submissions/{sub['id']}/decide",json={
        'request_key':'SIM-OWNER-ACCEPT','decision':'accepted','reason':'SIMULATED single-account exercise'}).json()['submission']
    assert result['status']=='accepted' and result['test_exercise'] and result['contains_simulated']
    assert len({e['actor_id'] for e in result['events']})==1
    assert all(e['test_owner'] and e['actor_role']=='selector' for e in result['events'])
    assert result['events'][0]['reviews'][0]['test_owner']
    owner.post('/api/session/scope',json={'scope':'formal'})
    assert owner.get(f"/api/workspaces/formal/submissions/{sub['id']}").status_code==404
    formal=upload(owner,csv_payload(sample_data()),scope='formal')
    assert run_once(settings)
    source=owner.get(f'/api/workspaces/formal/versions/{formal}').json()['sources'][0]
    assert owner.post(f"/api/workspaces/formal/versions/{formal}/sources/{source['id']}/reviews",json=review_body()).status_code==403
    from selection_agent.admin import configure_user
    configure_user(Database(settings),'reviewer','supervisor',['formal','test'],False,False)
    formal_reviewer=login(settings,'reviewer')
    assert formal_reviewer.post(f"/api/workspaces/formal/versions/{formal}/sources/{source['id']}/reviews",json=review_body()).status_code==200
    job=owner.post('/api/workspaces/formal/analyses',json={'version_id':formal,'request_key':'SIM-FORMAL-ANALYSIS','context':context()}).json()
    worker(settings)
    blocked=owner.post('/api/workspaces/formal/submissions',json={'request_key':'SIM-FORMAL-SUBMIT','analysis_id':job['id'],'sku':'0001','window':30}).json()
    assert not blocked['executed'] and any(b['code']=='simulated_formal_forbidden' for b in blocked['blockers'])
    assert selector.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]['verification']=='reviewed'


def test_formal_gate_requires_review_even_for_business_declarations(tmp_path):
    # Entirely synthetic values: these declarations isolate the formal permission branch.
    groups=sample_data()
    for rows in groups.values():
        for row in rows:
            row['nature']='actual'
    groups['sources'][0]['declaration']='business'
    settings,selector=setup(tmp_path)
    create_user(Database(settings),'reviewer',PASSWORD,'supervisor',['formal'])
    reviewer=login(settings,'reviewer')
    vid=upload(selector,csv_payload(groups))
    assert run_once(settings)
    job=selector.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-FORMAL','context':context()}).json()
    worker(settings)
    body={'request_key':'SIM-UNREVIEWED','analysis_id':job['id'],'sku':'0001','window':30}
    blocked=selector.post('/api/workspaces/formal/submissions',json=body).json()
    assert not blocked['executed'] and any(b['code']=='source_unreviewed' for b in blocked['blockers'])
    source=selector.get(f'/api/workspaces/formal/versions/{vid}').json()['sources'][0]
    assert reviewer.post(f"/api/workspaces/formal/versions/{vid}/sources/{source['id']}/reviews",json=review_body()).json()['executed']
    sub=selector.post('/api/workspaces/formal/submissions',json={**body,'request_key':'SIM-REVIEWED'}).json()['submission']
    accepted=reviewer.post(f"/api/workspaces/formal/submissions/{sub['id']}/decide",json={
        'request_key':'SIM-FORMAL-ACCEPT','decision':'accepted','reason':'SIMULATED formal-branch exercise'}).json()['submission']
    assert accepted['status']=='accepted' and not accepted['test_exercise'] and not accepted['contains_simulated']
    assert all(not e['test_owner'] for e in accepted['events'])


def ordered_race(first_client, first_path, first_body, table, second_client, second_path, second_body):
    """Pause a real write after BEGIN; the other connection must block before protected reads."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from sqlalchemy import event
    entered,release,attempted=Event(),Event(),Event()
    first_engine=first_client.app.state.database.engine
    second_engine=second_client.app.state.database.engine
    statements=[]
    def pause(conn,cursor,statement,parameters,context,many):
        if statement.startswith('INSERT INTO '+table) and not entered.is_set():
            entered.set()
            assert release.wait(5),'Race coordinator did not release the writer'
    def observe(conn,cursor,statement,parameters,context,many):
        statements.append(statement)
        if statement=='BEGIN IMMEDIATE':
            attempted.set()
    event.listen(first_engine,'before_cursor_execute',pause)
    event.listen(second_engine,'before_cursor_execute',observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(first_client.post,first_path,json=first_body)
            assert entered.wait(5)
            second=pool.submit(second_client.post,second_path,json=second_body)
            try:
                assert attempted.wait(5)
                assert statements==['BEGIN IMMEDIATE']
            finally:
                release.set()
            a,b=first.result(timeout=10),second.result(timeout=10)
        assert a.status_code==b.status_code==200,(a.text,b.text)
        return a.json(),b.json()
    finally:
        release.set()
        event.remove(first_engine,'before_cursor_execute',pause)
        event.remove(second_engine,'before_cursor_execute',observe)


@pytest.mark.parametrize('winner',['review','decision'])
def test_conflict_and_decision_race_uses_latest_state_after_write_lock(tmp_path,winner):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    decision_client=login(settings,'reviewer')
    source=selector.get(f'/api/workspaces/test/versions/{vid}').json()['sources'][0]
    review_path=f"/api/workspaces/test/versions/{vid}/sources/{source['id']}/reviews"
    decision_path=f"/api/workspaces/test/submissions/{sub['id']}/decide"
    decision={'request_key':'SIM-RACE-DECISION','decision':'accepted','reason':'SIMULATED concurrent decision'}
    conflict=review_body('SIM-RACE-CONFLICT','conflict')
    if winner=='review':
        a,b=ordered_race(reviewer,review_path,conflict,'source_reviews',decision_client,decision_path,decision)
        assert a['executed'] and not b['executed'] and b['reason']=='candidate_blocked'
    else:
        a,b=ordered_race(decision_client,decision_path,decision,'submission_events',reviewer,review_path,conflict)
        assert a['executed'] and b['executed']
    view=selector.get(f"/api/workspaces/test/submissions/{sub['id']}").json()
    assert view['status']==('pending' if winner=='review' else 'accepted')
    assert len(view['events'])==(1 if winner=='review' else 2)
    assert view['eligibility']['current_sources'][0]['status']=='conflict'


@pytest.mark.parametrize('winner',['withdraw','decision'])
def test_withdraw_and_decide_race_has_exactly_one_terminal_event(tmp_path,winner):
    _,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    path=f"/api/workspaces/test/submissions/{sub['id']}"
    withdraw={'request_key':'SIM-RACE-WITHDRAW'}
    decide={'request_key':'SIM-RACE-DECIDE','decision':'accepted','reason':'SIMULATED concurrent acceptance'}
    if winner=='withdraw':
        a,b=ordered_race(selector,path+'/withdraw',withdraw,'submission_events',reviewer,path+'/decide',decide)
    else:
        a,b=ordered_race(reviewer,path+'/decide',decide,'submission_events',selector,path+'/withdraw',withdraw)
    assert a['executed'] and not b['executed'] and b['reason']=='submission_not_pending'
    current=selector.get(path).json()
    assert current['status']==('withdrawn' if winner=='withdraw' else 'accepted')
    assert len(current['events'])==2


def test_lock_timeout_leaves_no_partial_submission_or_command_receipt(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    review_all(reviewer,vid)
    database=Database(settings)
    body={'request_key':'SIM-BUSY','analysis_id':aid,'sku':'0001','window':30}
    with database.engine.connect() as held:
        held.exec_driver_sql('BEGIN IMMEDIATE')
        response=selector.post('/api/workspaces/test/submissions',json=body)
        assert response.status_code==503 and response.json()['code']=='storage_busy'
        held.rollback()
    assert selector.get('/api/workspaces/test/submissions').json()['total']==0
    assert selector.post('/api/workspaces/test/submissions',json=body).json()['executed']


def test_negative_profit_with_supply_is_not_an_extra_submission_gate(tmp_path):
    groups=sample_data()
    for cost in groups['costs']:
        if cost['item']!='w':
            cost.update(original_value='0',aud_amount='0')
    _,selector,reviewer,vid,aid=prepared(tmp_path,groups)
    sub=submit_ready(selector,reviewer,vid,aid)
    assert sub['candidate']['windows']['30']['profit']['display']=='-30.00'
    assert reviewer.post(f"/api/workspaces/test/submissions/{sub['id']}/decide",json={
        'request_key':'SIM-NEGATIVE','decision':'accepted','reason':'SIMULATED explicit negative-profit review'}).json()['executed']


def test_anonymous_csrf_and_cross_scope_commands_are_rejected_by_server(tmp_path):
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    path=f"/api/workspaces/test/submissions/{sub['id']}"
    assert TestClient(create_app(settings),base_url=ORIGIN).get(path).status_code==401
    csrf=reviewer.headers.pop('X-CSRF-Token')
    assert reviewer.post(path+'/decide',json={'request_key':'SIM-CSRF','decision':'rejected','reason':'SIMULATED'}).status_code==403
    reviewer.headers['X-CSRF-Token']=csrf
    selector.post('/api/session/scope',json={'scope':'formal'})
    assert selector.get(path).status_code==409
    assert selector.get(path.replace('/test/','/formal/')).status_code==404
    body={'request_key':'SIM-CROSS','analysis_id':aid,'sku':'0001','window':30}
    assert selector.post('/api/workspaces/formal/submissions',json=body).status_code==404


def test_database_rejects_cross_scope_parents_and_history_overwrite(tmp_path):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    from uuid import uuid4
    settings,selector,reviewer,vid,aid=prepared(tmp_path)
    sub=submit_ready(selector,reviewer,vid,aid)
    accepted=reviewer.post(f"/api/workspaces/test/submissions/{sub['id']}/decide",json={
        'request_key':'SIM-ACCEPT','decision':'accepted','reason':'SIMULATED'}).json()['submission']
    db=Database(settings)
    # The database is a separate public integrity seam, exercised with independent connections.
    with db.engine.connect() as c:
        assert c.exec_driver_sql('PRAGMA foreign_keys').scalar_one()==1
        review=dict(c.execute(text('SELECT * FROM source_reviews LIMIT 1')).mappings().one())
    for table,column,value in [('source_reviews','status','conflict'),('submission_events','reason','overwrite'),('candidate_submissions','status','pending')]:
        with pytest.raises(IntegrityError):
            with db.write() as session:
                session.execute(text(f'UPDATE {table} SET {column}=:value'),{'value':value})
    with pytest.raises(IntegrityError,match='FOREIGN KEY'):
        with db.write() as session:
            columns=[k for k in review if k!='sequence']
            invalid={**review,'id':str(uuid4()),'scope':'formal'}
            session.execute(text('INSERT INTO source_reviews ('+','.join(columns)+') VALUES ('+','.join(':'+k for k in columns)+')'),invalid)
    with pytest.raises(IntegrityError,match='UNIQUE'):
        with db.write() as session:
            # Recreate pending twice for the same analysis/SKU: the partial unique index rejects it.
            values={'id':str(uuid4()),'analysis_id':aid,'version_id':vid,'scope':'test','sku':'0001','window':7,
                'recommendation_type':'listed','submitter_id':sub['submitter_id'],'created_at':1,'status':'pending','contains_simulated':1}
            sql=text('INSERT INTO candidate_submissions ('+','.join(values)+') VALUES ('+','.join(':'+k for k in values)+')')
            session.execute(sql,values)
            session.execute(sql,{**values,'id':str(uuid4()),'window':30})
    current=selector.get(f"/api/workspaces/test/submissions/{sub['id']}").json()
    assert current==accepted
