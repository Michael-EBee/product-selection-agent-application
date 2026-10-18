"""Task06 public HTTP/worker behavior, constructed inputs and real SQLite/processes."""
import pytest

from selection_agent.admin import create_user
from selection_agent.db import Database
from selection_agent.samples import sample_data
from selection_agent.worker import run_once
from tests.test_analysis import context, worker
from tests.test_decisions import login
from tests.test_imports import setup, upload, csv_payload
from tests.test_session import PASSWORD


def queued(tmp_path, groups=None):
    settings,client=setup(tmp_path)
    vid=upload(client,csv_payload(groups or sample_data()))
    assert run_once(settings)
    job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-QUEUE','context':context()}).json()
    return settings,client,vid,job


def test_only_initiator_can_cancel_queued_job_and_replay_keeps_terminal_state(tmp_path):
    settings,client,vid,job=queued(tmp_path)
    create_user(Database(settings),'other',PASSWORD,'selector',['formal'])
    other=login(settings,'other')
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    assert other.post(path+'/cancel',json={'request_key':'SIM-OTHER'}).status_code==403
    response=client.post(path+'/cancel',json={'request_key':'SIM-CANCEL'})
    assert response.status_code==200
    assert response.json()['executed'] and response.json()['job']['status']=='cancelled'
    replay=client.post(path+'/cancel',json={'request_key':'SIM-CANCEL'}).json()
    assert not replay['executed'] and replay['reason']=='replayed' and replay['job']['status']=='cancelled'
    worker(settings)
    assert client.get(path).json()['status']=='cancelled'
    assert client.get(path+'/results').status_code==409
    retry=client.post(path+'/retry',json={'request_key':'SIM-NO-RETRY'}).json()
    assert not retry['executed'] and retry['reason']=='analysis_not_failed'
    assert client.get(f'/api/workspaces/formal/analyses?version_id={vid}').json()['total']==1


def test_failed_task_retry_has_new_id_fixed_basis_and_single_receipt(tmp_path):
    settings,client,vid,job=queued(tmp_path)
    db=Database(settings)
    with db.write() as session:
        session.connection().exec_driver_sql("CREATE TRIGGER simulated_failure BEFORE INSERT ON analysis_results BEGIN SELECT RAISE(ABORT,'SIMULATED storage fault'); END")
    worker(settings)
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    assert client.get(path).json()['status']=='failed'
    with db.write() as session:
        session.connection().exec_driver_sql('DROP TRIGGER simulated_failure')
    newer=upload(client,csv_payload(sample_data()))
    assert run_once(settings)
    response=client.post(path+'/retry',json={'request_key':'SIM-RETRY'})
    assert response.status_code==200
    retried=response.json()
    assert retried['executed']
    new=retried['job']
    assert new['id']!=job['id'] and new['retry_of_id']==job['id']
    assert new['version_id']==vid!=newer and new['context']==job['context'] and new['rule_version']==job['rule_version']
    replay=client.post(path+'/retry',json={'request_key':'SIM-RETRY'}).json()
    assert not replay['executed'] and replay['job']['id']==new['id']
    assert client.post(path+'/cancel',json={'request_key':'SIM-RETRY'}).status_code==409
    worker(settings)
    assert client.get(f"/api/workspaces/formal/analyses/{new['id']}").json()['status']=='completed'
    assert client.get(path).json()['status']=='failed'
    assert client.get('/api/workspaces/formal/submissions').json()['total']==0


@pytest.mark.parametrize('count,expected',[ (100,[100]),(101,[100,1]) ])
def test_unique_sku_batches_publish_only_after_global_ranking(tmp_path,count,expected):
    groups=sample_data(skus=count)
    other={**groups['sources'][0],'record_id':'SIM-ALT-ROW','source_id':'SIM-ALT'}
    groups['sources'].append(other)
    groups['products'].append({**groups['products'][0],'record_id':'SIM-ALT-PRODUCT','source_id':'SIM-ALT','source_product_id':'SIM-ALT-ID'})
    for cost in groups['costs']:
        if cost['sku']==f'{count:04}' and cost['item']=='p':
            cost.update(original_value='23',aud_amount='23')
    settings,client=setup(tmp_path)
    vid=upload(client,csv_payload(groups))
    assert run_once(settings)
    job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-BATCH',
        'context':context([f'{i:04}' for i in range(1,count+1)])}).json()
    worker(settings)
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    state=client.get(path).json()
    assert state['status']=='completed' and state['completed_skus']==state['total_skus']==count
    assert state['total_batches']==state['completed_batches']==len(expected)
    assert [b['sku_count'] for b in state['batches']]==expected
    assert state['published_at'] is not None
    first=client.get(path+'/results').json()['results'][0]
    assert first['sku']==f'{count:04}' and first['windows']['30']['rank']==1
    rows=[]
    for offset in range(0,count,20):
        rows.extend(client.get(path+'/results',params={'offset':offset}).json()['results'])
    assert len({r['sku'] for r in rows})==count
    assert [r['windows']['30']['rank'] for r in rows]==list(range(1,count+1))


def test_second_batch_storage_fault_retains_progress_without_publishing(tmp_path):
    settings,client=setup(tmp_path)
    vid=upload(client,csv_payload(sample_data(skus=101)))
    assert run_once(settings)
    job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-PARTIAL',
        'context':context([f'{i:04}' for i in range(1,102)])}).json()
    with Database(settings).write() as session:
        session.connection().exec_driver_sql("CREATE TRIGGER simulated_batch_failure BEFORE INSERT ON analysis_results WHEN NEW.sku='0101' BEGIN SELECT RAISE(ABORT,'SIMULATED second batch fault'); END")
    worker(settings)
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    state=client.get(path).json()
    assert state['status']=='failed' and state['completed_skus']==100 and state['completed_batches']==1
    assert state['published_at'] is None and state['fingerprint'] is None
    assert client.get(path+'/results').status_code==client.get(path+'/sku?sku=0001').status_code==409
    blocked=client.post('/api/workspaces/formal/submissions',json={'request_key':'SIM-NO-PARTIAL','analysis_id':job['id'],'sku':'0001','window':30}).json()
    assert not blocked['executed'] and any(b['code']=='analysis_incomplete' for b in blocked['blockers'])


def test_all_deferred_results_complete_and_validation_time_is_included(tmp_path):
    groups=sample_data()
    groups['sales'].pop()
    settings,client,vid,job=queued(tmp_path,groups)
    worker(settings)
    state=client.get(f"/api/workspaces/formal/analyses/{job['id']}").json()
    assert state['status']=='completed' and state['completed_skus']==1
    page=client.get(f"/api/workspaces/formal/analyses/{job['id']}/results").json()
    assert page['ranked']==0 and page['deferred']==1
    timing=state['timing']
    assert timing['received_at']<=timing['validation_started_at']<=timing['validation_finished_at']<=state['created_at']
    assert state['created_at']<=state['started_at']<=state['published_at']
    assert timing['precheck_and_execution_seconds']==timing['validation_seconds']+timing['execution_seconds']


def test_worker_service_reports_never_started_and_clean_stop(tmp_path):
    settings,client,vid,job=queued(tmp_path)
    response=client.get('/api/workspaces/formal/worker')
    assert response.status_code==200
    assert response.json()['state']=='never_started' and not response.json()['available']
    worker(settings)
    service=client.get('/api/workspaces/formal/worker').json()
    assert service['state']=='stopped' and not service['available']
    assert service['instance_id'] and service['started_at']<=service['heartbeat_at']<=service['stopped_at']


def test_real_worker_termination_stale_heartbeat_and_restart_preserve_queue_and_decision(tmp_path):
    import os,subprocess,sys,time
    from tests.test_decisions import prepared,submit_ready
    settings,selector,reviewer,vid,old_aid=prepared(tmp_path,sample_data(skus=101))
    old=submit_ready(selector,reviewer,vid,old_aid)
    old_path=f"/api/workspaces/test/submissions/{old['id']}"
    running=selector.post('/api/workspaces/test/analyses',json={'version_id':vid,'request_key':'SIM-PROCESS',
        'context':context([f'{i:04}' for i in range(1,102)])}).json()
    create_user(Database(settings),'other',PASSWORD,'selector',['test'])
    other=login(settings,'other')
    waiting=other.post('/api/workspaces/test/analyses',json={'version_id':vid,'request_key':'SIM-WAITING','context':context()}).json()
    marker=tmp_path/'SIM-process-gate'
    env={**os.environ,'SELECTION_DATA_DIR':str(tmp_path)}
    def until(predicate,timeout=15):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            value=predicate()
            if value:
                return value
            time.sleep(0.025)
        pytest.fail('SIMULATED process condition not observed before deadline')
    with (tmp_path/'SIM-worker-log.txt').open('w',encoding='utf-8') as log:
        proc=subprocess.Popen([sys.executable,'-m','tests.worker_probe',str(marker)],env=env,stdout=log,stderr=log)
        try:
            until(marker.exists)
            path=f"/api/workspaces/test/analyses/{running['id']}"
            progress=selector.get(path).json()
            assert progress['status']=='running' and progress['completed_skus']==100 and progress['completed_batches']==1
            assert selector.get(path+'/results').status_code==409
            assert other.get(f"/api/workspaces/test/analyses/{waiting['id']}").json()['status']=='queued'
            service=selector.get('/api/workspaces/test/worker').json()
            assert service['available']
            until(lambda:selector.get('/api/workspaces/test/worker').json()['heartbeat_at']>service['heartbeat_at'])
            competitor=subprocess.run([sys.executable,'-m','selection_agent.cli','worker','--once'],env=env,capture_output=True,text=True,timeout=10)
            assert competitor.returncode!=0 and 'already running' in competitor.stderr
            assert selector.get(path).json()['status']=='running'
            cancel=selector.post(path+'/cancel',json={'request_key':'SIM-RUNNING-CANCEL'}).json()
            assert not cancel['executed'] and cancel['reason']=='analysis_not_queued' and cancel['job']['status']=='running'
            decided=reviewer.post(old_path+'/decide',json={'request_key':'SIM-WHILE-RUNNING','decision':'accepted','reason':'SIMULATED web remains usable'}).json()
            assert decided['executed'] and decided['submission']['status']=='accepted'
            proc.kill()
            proc.wait(timeout=10)
            until(lambda: not selector.get('/api/workspaces/test/worker').json()['available'])
            assert selector.get('/api/workspaces/test/worker').json()['state']=='unavailable'
            assert selector.get(path).json()['status']=='running'
            worker(settings)
            failed=selector.get(path).json()
            assert failed['status']=='failed' and failed['failure_code']=='ANALYSIS_INTERRUPTED'
            assert failed['completed_skus']==100 and failed['published_at'] is None
            assert other.get(f"/api/workspaces/test/analyses/{waiting['id']}").json()['status']=='completed'
            assert reviewer.get(old_path).json()['status']=='accepted'
            assert reviewer.get(old_path).json()['candidate']==old['candidate']
            retry=selector.post(path+'/retry',json={'request_key':'SIM-PROCESS-RETRY'}).json()['job']
            worker(settings)
            complete=selector.get(f"/api/workspaces/test/analyses/{retry['id']}").json()
            assert complete['status']=='completed' and complete['completed_skus']==101 and complete['completed_batches']==2
            assert complete['context']==running['context'] and complete['retry_of_id']==running['id']
            assert selector.get(path).json()['status']=='failed'
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


@pytest.mark.parametrize('winner',['cancel','worker'])
def test_cancel_and_claim_race_acquires_lock_before_protected_reads(tmp_path,winner):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    from selection_agent.analyses import run_analysis_once
    settings,client,vid,job=queued(tmp_path)
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    entered,attempted,release=Event(),Event(),Event()
    cancel_engine=client.app.state.database.engine
    loser_statements=[]
    def observe(conn,cursor,sql,parameters,context,many):
        actor='cancel' if conn.engine is cancel_engine else 'worker'
        if actor!=winner:
            loser_statements.append(sql)
            if sql=='BEGIN IMMEDIATE':attempted.set()
        target='INSERT INTO command_receipts' if winner=='cancel' else 'UPDATE analysis_jobs'
        if actor==winner and sql.startswith(target) and not entered.is_set():
            entered.set()
            assert release.wait(5)
    event.listen(Engine,'before_cursor_execute',observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            cancel=lambda:client.post(path+'/cancel',json={'request_key':'SIM-CANCEL-RACE'})
            claim=lambda:run_analysis_once(settings)
            first=pool.submit(cancel if winner=='cancel' else claim)
            assert entered.wait(5)
            second=pool.submit(claim if winner=='cancel' else cancel)
            try:
                assert attempted.wait(5)
                assert loser_statements==['BEGIN IMMEDIATE']
            finally:
                release.set()
            a,b=first.result(timeout=10),second.result(timeout=10)
        response,worked=(a,b) if winner=='cancel' else (b,a)
        assert response.status_code==200
        assert response.json()['executed']==(winner=='cancel')
        assert worked==(winner=='worker')
        state=client.get(path).json()
        assert state['status']==('cancelled' if winner=='cancel' else 'completed')
    finally:
        release.set()
        event.remove(Engine,'before_cursor_execute',observe)


def test_two_sessions_retry_the_same_failed_command_only_once(tmp_path):
    from tests.test_decisions import ordered_race
    settings,client,vid,job=queued(tmp_path)
    with Database(settings).write() as session:
        session.connection().exec_driver_sql("CREATE TRIGGER simulated_failure BEFORE INSERT ON analysis_results BEGIN SELECT RAISE(ABORT,'SIMULATED fault'); END")
    worker(settings)
    duplicate=login(settings,'importer')
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    body={'request_key':'SIM-RETRY-RACE'}
    a,b=ordered_race(client,path+'/retry',body,'command_receipts',duplicate,path+'/retry',body)
    assert a['executed'] and not b['executed'] and b['reason']=='replayed'
    assert a['job']['id']==b['job']['id']
    assert client.get('/api/workspaces/formal/analyses').json()['total']==2


def test_validation_process_termination_preserves_originals_and_next_upload(tmp_path):
    import os,subprocess,sys,time
    settings,client=setup(tmp_path)
    first=upload(client,csv_payload(sample_data()))
    # Ensure deterministic validation order, rather than random UUID order in the same second.
    with Database(settings).write() as session:
        from sqlalchemy import text
        session.execute(text('UPDATE data_versions SET received_at=received_at-1 WHERE id=:id'),{'id':first})
    second=upload(client,csv_payload(sample_data()))
    marker=tmp_path/'SIM-validation-gate'
    env={**os.environ,'SELECTION_DATA_DIR':str(tmp_path)}
    with (tmp_path/'SIM-validation-log.txt').open('w',encoding='utf-8') as log:
        proc=subprocess.Popen([sys.executable,'-m','tests.worker_probe',str(marker),'validation'],env=env,stdout=log,stderr=log)
        try:
            deadline=time.monotonic()+10
            while not marker.exists() and time.monotonic()<deadline:time.sleep(0.025)
            assert marker.exists()
            path=f'/api/workspaces/formal/versions/{first}'
            during=client.get(path).json()
            assert during['status']=='validating'
            proc.kill()
            proc.wait(timeout=10)
            worker(settings)
            failed=client.get(path).json()
            assert failed['status']=='failed' and failed['failure_code']=='VALIDATION_INTERRUPTED'
            assert failed['files']==during['files']
            assert all(f['complete'] for f in failed['files'])
            for f in failed['files']:
                assert client.get(path+'/files/'+f['id']).status_code==200
            assert client.get(f'/api/workspaces/formal/versions/{second}').json()['status']=='ready'
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


def test_queue_commands_enforce_scope_csrf_and_reject_unavailable_fixed_rules(tmp_path):
    from sqlalchemy import text
    settings,client,vid,job=queued(tmp_path)
    path=f"/api/workspaces/formal/analyses/{job['id']}"
    csrf=client.headers.pop('X-CSRF-Token')
    assert client.post(path+'/cancel',json={'request_key':'SIM-CSRF'}).status_code==403
    client.headers['X-CSRF-Token']=csrf
    assert client.post(path+'/cancel',json={'request_key':' \t'}).status_code==422
    assert client.post(path.replace('/formal/','/test/')+'/cancel',json={'request_key':'SIM-SCOPE'}).status_code==409
    with Database(settings).write() as session:
        session.execute(text("UPDATE analysis_jobs SET rule_version='SIM-UNAVAILABLE' WHERE id=:id"),{'id':job['id']})
    worker(settings)
    assert client.get(path).json()['failure_code']=='RULE_UNAVAILABLE'
    result=client.post(path+'/retry',json={'request_key':'SIM-FIXED-OLD-RULE'}).json()
    assert not result['executed'] and result['reason']=='rule_unavailable'
    assert client.get('/api/workspaces/formal/analyses').json()['total']==1


def test_validation_elapsed_includes_normalized_record_persistence(tmp_path,monkeypatch):
    import time
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    from selection_agent.analyses import run_analysis_once
    settings,client=setup(tmp_path)
    vid=upload(client,csv_payload(sample_data()))
    tick=[time.time()+1]
    advanced=False
    def persistence_delay(conn,cursor,sql,parameters,context,many):
        nonlocal advanced
        if sql.startswith('INSERT INTO input_records') and not advanced:
            tick[0]+=20
            advanced=True
    monkeypatch.setattr(time,'time',lambda:tick[0])
    event.listen(Engine,'before_cursor_execute',persistence_delay)
    try:
        assert run_once(settings)
        job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-TIMING','context':context()}).json()
        assert run_analysis_once(settings)
        timing=client.get(f"/api/workspaces/formal/analyses/{job['id']}").json()['timing']
        assert advanced and timing['validation_seconds']==20
        assert timing['precheck_and_execution_seconds']>=20
    finally:
        event.remove(Engine,'before_cursor_execute',persistence_delay)
