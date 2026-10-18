"""Run fixed synthetic local HTTP loads and two-person operations; never uses existing data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--port',type=int,default=8014)
    args=parser.parse_args()
    if os.name!='nt':
        parser.error('This counter adapter measures Windows locally; target Ubuntu is task 12')
    from windows_metrics import Sampler,owned_pids
    from selection_agent.admin import create_user
    from selection_agent.cli import DEMO_PASSWORD
    from selection_agent.config import Settings
    from selection_agent.db import Database
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'runtime') or output.exists():
        parser.error('Use a new output directory under this checkout/runtime; existing data is preserved')
    if not 1024<=args.port<=65535:
        parser.error('Use a non-privileged local port')
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1',args.port))
    fixtures=ROOT/'templates/acceptance-v1'
    manifest=json.loads((fixtures/'manifest.json').read_text(encoding='utf-8'))
    for name,fixture in manifest['fixtures'].items():
        for filename,record in fixture['files'].items():
            assert hashlib.sha256((fixtures/name/filename).read_bytes()).hexdigest()==record['sha256'],'Frozen sample changed'
    output.mkdir(parents=True)
    origin=f'http://127.0.0.1:{args.port}'
    env={**os.environ,'SELECTION_DATA_DIR':str(output/'data'),'SELECTION_PUBLIC_ORIGIN':origin,
        'SELECTION_AI_MODE':'stub','SELECTION_AI_STUB_FAULT':'network','SELECTION_AI_TIMEOUT_SECONDS':'60'}
    options={'cwd':ROOT,'env':env,'creationflags':subprocess.CREATE_NO_WINDOW}
    subprocess.run([sys.executable,'-m','selection_agent.cli','seed-demo'],**options,check=True,capture_output=True,timeout=30)
    create_user(Database(Settings(data_dir=output/'data')),'SIM_LOAD_OPERATOR',DEMO_PASSWORD,'selector',['test'])
    processes=[];handles=[];roots=[];clients=[];sampler=Sampler(roots)
    counts={'request_body_bytes':0,'response_body_bytes':0,'requests':0}
    concurrent={'analysis_id':None}
    report={'schema':'local-acceptance-v1','nature':'simulated','platform':platform.platform(),'python':sys.version.split()[0],
        'processor_logical_count':os.cpu_count(),'manifest_sha256':hashlib.sha256((fixtures/'manifest.json').read_bytes()).hexdigest(),
        'rule':'recommendations-v2','contract':'selection-input-v1','mapping':'SIM-MAP-v1','runs':[],'operations':[]}
    def launch(name,command):
        log=(output/f'{name}.log').open('wb');handles.append(log)
        process=subprocess.Popen([sys.executable,*command],**options,stdout=log,stderr=subprocess.STDOUT)
        processes.append(process);roots.append(process.pid)
        return process
    def request(client,method,path,**kwargs):
        started=time.perf_counter();response=client.request(method,path,**kwargs)
        counts['requests']+=1;counts['request_body_bytes']+=len(response.request.content);counts['response_body_bytes']+=len(response.content)
        assert response.status_code in {200,201,202},f'HTTP {method} failed with {response.status_code}'
        return response,round(time.perf_counter()-started,6)
    def operation(client,name,method,path,**kwargs):
        state=None
        if 'during-analysis' in name:
            state=request(client,'GET',f"/api/workspaces/test/analyses/{concurrent['analysis_id']}")[0].json()['status']
            assert state=='running','The operation must actually overlap a running fixed-load analysis'
        response,seconds=request(client,method,path,**kwargs)
        report['operations'].append({'name':name,'seconds':seconds,'status':response.status_code,'analysis_state_before':state})
        return response.json()
    def login(name):
        client=httpx.Client(base_url=origin,timeout=10,trust_env=False);clients.append(client)
        identity=operation(client,f'login:{name}','POST','/api/session/login',json={'username':name,'password':DEMO_PASSWORD},headers={'Origin':origin})
        client.headers.update({'Origin':origin,'X-CSRF-Token':identity['csrf_token']})
        request(client,'POST','/api/session/scope',json={'scope':'test'})
        return client
    def wait_json(client,path,statuses,limit=30):
        until=time.perf_counter()+limit
        while time.perf_counter()<until:
            result=request(client,'GET',path)[0].json()
            if result['status'] in statuses:
                return result
            assert result['status'] not in {'failed','invalid','interrupted','cancelled'},'Unexpected terminal job status'
            time.sleep(.02)
        raise TimeoutError('Local acceptance status did not complete')
    base='/api/workspaces/test'
    ctx={'evaluation_date':'2026-10-16','timezone':'Australia/Sydney','skus':[f'{n:04}' for n in range(1,101)],
        'history_sources':{f'{n:04}':['SIM-SOURCE'] for n in range(1,101)},'assumptions':{}}
    def analyze(client,vid):
        return operation(client,'analysis-enqueue','POST',base+'/analyses',json={'version_id':vid,'context':ctx,'request_key':str(uuid4())})
    def full_results(client,job):
        records={}
        for window in [7,30]:
            rows=[]
            for offset in range(0,100,20):
                page=request(client,'GET',f"{base}/analyses/{job['id']}/results",params={'window':window,'offset':offset,'kind':'listed'})[0].json()
                assert page['total']==page['ranked']==100 and page['deferred']==0
                rows+=page['results']
            assert [r['sku'] for r in rows]==ctx['skus']
            assert [r['windows'][str(window)]['rank'] for r in rows]==list(range(1,101))
            if window==30:
                # Independently known: last 30 days 60 shipped, margin AUD9/unit, storage AUD30.
                assert all(r['windows']['30']['sold']['display']=='60.00' and r['windows']['30']['profit']['display']=='510.00' for r in rows)
            records[str(window)]=len(rows)
        return records
    def run_load(client,kind,number,cold=False):
        folder=fixtures/'load-100'
        files=[('simulated.xlsx','workbook',(folder/'simulated.xlsx').read_bytes())] if kind=='xlsx' else [(p.name,p.stem,p.read_bytes()) for p in sorted(folder.glob('*.csv'))]
        upload_started=time.perf_counter()
        version=request(client,'POST',base+'/versions',json={'files':[{'name':n,'kind':k,'size':len(v)} for n,k,v in files]})[0].json()
        vid=version['id']
        for attachment,(_,_,data) in zip(version['files'],files):
            request(client,'PUT',f"{base}/versions/{vid}/files/{attachment['id']}",content=data)
        # Conservative monotonic bound begins before complete(), after every byte has arrived.
        # It includes validation/analysis queue and hand-off overhead, so it is not an undercount.
        started=time.perf_counter()
        request(client,'POST',f'{base}/versions/{vid}/complete')
        ready=wait_json(client,f'{base}/versions/{vid}',{'ready'})
        assert ready['counts']==manifest['fixtures']['load-100']['counts'] and ready['deferred_skus']==[]
        job=analyze(client,vid)
        complete=wait_json(client,f"{base}/analyses/{job['id']}",{'completed'})
        assert complete['completed_skus']==complete['total_skus']==100 and complete['completed_batches']==1
        records=full_results(client,job)
        finished=time.perf_counter()
        record={'format':kind,'iteration':number,'cold_load':cold,'input_bytes':sum(len(v) for _,_,v in files),
            'version_id':vid,'analysis_id':job['id'],'fingerprint':complete['fingerprint'],'results_per_window':records,
            'validation_to_full_visible_upper_seconds':round(finished-started,4),
            'upload_to_full_visible_seconds':round(finished-upload_started,4),
            'validation_queue_seconds_coarse':ready['started_at']-ready['received_at'],
            'analysis_queue_seconds_coarse':complete['timing']['queue_seconds'],
            'server_timing_coarse':complete['timing'],'resources':sampler.window(upload_started,finished)}
        report['runs'].append(record)
        print(json.dumps({k:record[k] for k in ['format','iteration','cold_load','validation_to_full_visible_upper_seconds']}),flush=True)
        return vid,job
    try:
        sampler.thread.start();cold_started=time.perf_counter()
        launch('web',['-m','uvicorn','selection_agent.app:app','--host','127.0.0.1','--port',str(args.port),'--no-access-log'])
        probe=httpx.Client(base_url=origin,timeout=1,trust_env=False);clients.append(probe)
        until=time.perf_counter()+20
        while True:
            try:
                if probe.get('/login').status_code==200:
                    break
            except httpx.HTTPError:
                pass
            assert processes[0].poll() is None,'Web exited during startup'
            if time.perf_counter()>until:
                raise TimeoutError('Web startup did not become ready')
            time.sleep(.02)
        report['cold_web_ready_seconds']=round(time.perf_counter()-cold_started,4)
        report['cold_web_resources']=sampler.window(cold_started,time.perf_counter())
        launch('worker',['-m','selection_agent.cli','worker']);launch('ai-worker',['-m','selection_agent.cli','ai-worker'])
        selector=login('demo_selector');reviewer=login('demo_supervisor');other=login('SIM_LOAD_OPERATOR')
        run_load(selector,'csv',0,cold=True)
        for kind in ['csv','xlsx']:
            for number in range(1,4):
                vid,baseline=run_load(selector,kind,number)
        assert len({r['fingerprint'] for r in report['runs']})==1,'Equivalent fixed business input changed results'
        version=request(reviewer,'GET',f'{base}/versions/{vid}')[0].json()
        for source in version['sources']:
            operation(reviewer,'source-review','POST',f"{base}/versions/{vid}/sources/{source['id']}/reviews",json={
                'request_key':str(uuid4()),'status':'reviewed','method':'SIMULATED local load review',
                'evidence':{'materials':'SIMULATED frozen source','scope':'SIMULATED seller/market/period','mapping':'SIM-MAP-v1',
                    'natures':'SIMULATED inputs stay simulated','issues':'SIMULATED exercise only'},'conclusion':'SIMULATED reviewed','limitations':'No actual business-source validation'})
        review_started=time.perf_counter()
        first=analyze(selector,vid)
        wait_json(selector,f"{base}/analyses/{first['id']}",{'running'})
        concurrent['analysis_id']=first['id']
        operation(reviewer,'list-during-analysis','GET',base+'/submissions')
        operation(reviewer,'results-during-analysis','GET',f"{base}/analyses/{baseline['id']}/results")
        operation(reviewer,'detail-during-analysis','GET',f"{base}/analyses/{baseline['id']}/sku",params={'sku':'0001'})
        submission=operation(selector,'submit-during-analysis','POST',base+'/submissions',json={
            'request_key':str(uuid4()),'analysis_id':baseline['id'],'sku':'0001','window':30,'previous_id':None})
        assert submission['executed']
        decision=operation(reviewer,'decide-during-analysis','POST',f"{base}/submissions/{submission['submission']['id']}/decide",json={
            'request_key':str(uuid4()),'decision':'accepted','reason':'SIMULATED two-person review while analysis runs'})
        assert decision['executed']
        question=operation(selector,'ask-during-analysis','POST',f"{base}/analyses/{baseline['id']}/questions",json={
            'request_key':str(uuid4()),'question':'Explain fixed profit','skus':['0001'],'window':30,'topic':'costs','history_ids':[],'language':'en'})
        review_phase=wait_json(selector,f"{base}/analyses/{first['id']}",{'completed'})
        review_resources=sampler.window(review_started,time.perf_counter())
        # Separate two-person phase: both actors here are selectors; the reviewer is idle.
        queue_started=time.perf_counter()
        first=analyze(selector,vid)
        wait_json(selector,f"{base}/analyses/{first['id']}",{'running'})
        second=analyze(other,vid)
        assert second['status']=='queued'
        a=wait_json(selector,f"{base}/analyses/{first['id']}",{'completed'})
        b=wait_json(other,f"{base}/analyses/{second['id']}",{'completed'})
        queue_resources=sampler.window(queue_started,time.perf_counter())
        assert b['started_at']>=a['finished_at']
        assert a['fingerprint']==b['fingerprint']==report['runs'][-1]['fingerprint']
        full_results(selector,a);full_results(other,b)
        ai=wait_json(selector,f"{base}/ai/requests/{question['id']}",{'failed'})
        assert ai['failure_code']=='AI_NETWORK_ERROR'
        report['two_person']={'analysis_and_review':{'actors':['demo_selector','demo_supervisor'],
                'analysis_id':review_phase['id'],'decision':'accepted','ai_failure':'AI_NETWORK_ERROR','fixed_baseline_retained':True,'resources':review_resources},
            'two_selectors_queue':{'actors':['demo_selector','SIM_LOAD_OPERATOR'],'first_analysis_id':a['id'],
                'second_analysis_id':b['id'],'second_initial_status':second['status'],
                'second_queue_seconds_coarse':b['timing']['queue_seconds'],'serialized':True,'completed_skus_each':100,'resources':queue_resources}}
        assert all(p.poll() is None for p in processes),'An application process exited unexpectedly'
        report['resources']=sampler.finish()
        (output/'resources.jsonl').write_text(''.join(json.dumps(p)+'\n' for p in sampler.observations),encoding='utf-8')
        assert report['resources']['samples']>0 and not report['resources']['counter_errors'],'Counter sampling incomplete'
        report['network']={**counts,'scope':'Loopback HTTP body bytes only; protocol headers and host background traffic excluded; no external model adapter'}
        report['targets_local_only']={'all_100_sku_upper_bounds_under_30s':all(r['validation_to_full_visible_upper_seconds']<=30 for r in report['runs']),
            'all_recorded_operations_under_2s':all(o['seconds']<=2 for o in report['operations']),
            'sampled_application_working_set_under_1GB':report['resources']['working_set_sum_peak_bytes']<=1_000_000_000,
            'no_application_unexpected_exit':True}
        report['passed_local']=all(report['targets_local_only'].values())
        report['limits']='Windows local loopback only. No target-server, external model, real data, TLS, restore, prediction accuracy or system OOM-event acceptance. Cold means new service processes, not flushed OS caches. Integer server queue times are coarse; monotonic upper bounds include queue overhead.'
        (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'passed_local':report['passed_local'],'output':str(output/'report.json'),'targets':report['targets_local_only']}),flush=True)
        assert report['passed_local'],'A local measurement target failed; retain the full report'
    except BaseException as error:
        report['passed_local']=False
        report['failure_type']=type(error).__name__
        report['network']={**counts,'scope':'Loopback HTTP body bytes only'}
        if sampler.thread.is_alive():
            try:
                report['resources']=sampler.finish()
            except OSError:
                report['counter_failure']=True
        (output/'resources.jsonl').write_text(''.join(json.dumps(p)+'\n' for p in sampler.observations),encoding='utf-8')
        (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        raise
    finally:
        if sampler.thread.is_alive():
            sampler.stop.set();sampler.thread.join(5)
        for client in clients:
            client.close()
        # Only descendants of processes launched by this run are eligible for termination.
        owned=owned_pids([p.pid for p in processes if p.poll() is None])
        for pid in sorted(owned-set(roots)) + sorted(owned&set(roots)):
            try:
                os.kill(pid,signal.SIGTERM)
            except (ProcessLookupError,OSError):
                pass
        for process in processes:
            process.wait(timeout=10)
        for handle in handles:
            handle.close()


if __name__=='__main__':
    main()
