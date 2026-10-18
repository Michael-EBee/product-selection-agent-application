"""Existing-product analysis through HTTP and a separate persistent worker process."""
import json
import os
import subprocess
import sys
import time
from fractions import Fraction
from copy import deepcopy

from tests.test_imports import setup, upload, csv_payload
from selection_agent.samples import sample_data
from selection_agent.worker import run_once
from tests.analysis_examples import prd_examples


def worker(settings):
    result = subprocess.run([sys.executable, '-m', 'selection_agent.cli', 'worker', '--once'],
        env={**os.environ, 'SELECTION_DATA_DIR': str(settings.data_dir)}, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, 'Worker maintenance failed'


def context(skus=('0001',), day='2026-10-16'):
    return {'evaluation_date': day, 'timezone': 'Australia/Sydney', 'skus': list(skus),
            'history_sources': {s: ['SIM-SOURCE'] for s in skus}, 'assumptions': {}}


def test_analysis_is_queued_executed_by_worker_and_saved_with_exact_results(tmp_path):
    settings, client = setup(tmp_path)
    vid = upload(client, csv_payload(sample_data()))
    assert run_once(settings)
    response = client.post('/api/workspaces/formal/analyses', json={
        'version_id': vid, 'request_key': 'SIM-FIRST', 'context': context()})
    assert response.status_code == 202, response.text
    job = response.json()
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    assert job['status'] == 'queued'
    assert client.get(path + '/results?window=30').status_code == 409
    worker(settings)
    complete = client.get(path).json()
    assert complete['status'] == 'completed'
    assert complete['completed_skus'] == 1
    result = client.get(path + '/sku?sku=0001').json()
    assert result['windows']['30']['sold']['numerator'] == '58'
    assert result['windows']['30']['sold']['denominator'] == '1'
    assert result['windows']['30']['profit']['display'] == '492.00'
    assert result['windows']['30']['rank'] == 1
    assert len(result['trajectory']) == 30
    assert result['evidence']
    assert complete['fingerprint']


def test_prd_hand_calculations_both_windows_and_independent_ranking(tmp_path):
    settings, client = setup(tmp_path)
    vid = upload(client, csv_payload(prd_examples()))
    run_once(settings)
    response = client.post('/api/workspaces/formal/analyses', json={
        'version_id': vid, 'request_key': 'SIM-PRD-16.6', 'context': context(['A', 'B', 'C', 'D', 'I', 'J'])})
    assert response.status_code == 202
    path = f"/api/workspaces/formal/analyses/{response.json()['id']}"
    worker(settings)
    # Literals from approved PRD 16.6; no call to calculation code creates expected values.
    expected = {
        'A': [('14.00', '0.70', '153.30'), ('60.00', '3.00', '657.00')],
        'B': [('10.00', '0.50', '109.50'), ('10.00', '0.50', '109.50')],
        'C': [('0.00', '0.00', '0.00'), ('42.00', '2.10', '459.90')],
        'D': [('0.00', '0.30', '-0.30'), ('42.00', '2.60', '459.40')],
        'I': [('0.00', '0.70', '-0.70'), ('0.00', '3.00', '-3.00')],
        'J': [('2.00', '0.40', '21.60'), ('2.00', '0.40', '21.60')],
    }
    for sku, examples in expected.items():
        detail = client.get(path + '/sku', params={'sku': sku}).json()
        for h, values in zip(('7', '30'), examples):
            w = detail['windows'][h]
            assert (w['sold']['display'], w['costs']['w']['display'], w['profit']['display']) == values
            assert w['deferred'] is (sku in {'C', 'D'} and h == '7')
    thirty = client.get(path + '/results?window=30').json()
    seven = client.get(path + '/results?window=7').json()
    assert [r['sku'] for r in thirty['results']] == ['A', 'C', 'D', 'B', 'J', 'I']
    assert [r['sku'] for r in seven['results']] == ['A', 'B', 'J', 'I', 'C', 'D']
    assert seven['ranked'] == 4 and seven['deferred'] == 2
    a = client.get(path + '/sku?sku=A').json()['windows']['7']
    assert a['revenue']['display'] == '420.00'
    assert {k: v['display'] for k, v in a['costs'].items()} == {
        'c_buy': '112.00', 'c_inbound': '28.00', 'c_commission': '42.00', 'c_fba': '56.00',
        'c_ad': '14.00', 'c_return': '14.00', 'w': '0.70'}


def test_available_boundaries_and_intraday_ceiling_use_the_business_timezone(tmp_path):
    settings, client = setup(tmp_path)
    cases = ['E', 'F', 'G', 'H', 'MID', 'EXACT']
    groups = sample_data(skus=6)
    renamed = dict(zip([f'{i:04}' for i in range(1, 7)], cases))
    for rows in groups.values():
        for row in rows:
            if 'sku' in row:
                row['sku'] = renamed[row['sku']]
    for row in groups['sales']:
        row['quantity'] = '2'
    for row in groups['inventory']:
        row.update(quantity='100', sellable_quantity='0', location='transit', available_at='')
    for stock in list(groups['inventory']):
        sku = stock['sku']
        day = {'E': '2026-10-22', 'F': '2026-10-23', 'G': '2026-11-14', 'H': '2026-11-15'}.get(sku, '')
        timestamp = {'MID': '2026-10-22T01:00:00+00:00', 'EXACT': '2026-10-21T13:00:00+00:00'}.get(sku, '')
        groups['inventory'].append({**stock, 'record_id': stock['record_id'] + '-PLAN', 'record_type': 'plan',
            'stock_ref': stock['record_id'], 'available_date': day, 'available_at': timestamp, 'plan_basis': 'SIMULATED boundary'})
    from selection_agent.import_contract import FIELDS_V2
    vid = upload(client, csv_payload(groups, FIELDS_V2), contract_version='selection-input-v2')
    run_once(settings)
    state = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert state['status'] == 'ready' and state['deferred_skus'] == [], state['issues']
    job = client.post('/api/workspaces/formal/analyses', json={'version_id': vid,
        'request_key': 'SIM-BOUNDARIES', 'context': context(cases)}).json()
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    for sku, sold7, sold30 in [('E','2.00','48.00'), ('F','0.00','46.00'), ('G','0.00','2.00'),
                              ('H','0.00','0.00'), ('MID','0.00','46.00'), ('EXACT','2.00','48.00')]:
        result = client.get(path + '/sku', params={'sku':sku}).json()
        assert result['windows']['7']['sold']['display'] == sold7
        assert result['windows']['30']['sold']['display'] == sold30


def test_missing_cost_does_not_hide_changed_date_history_and_stock_problems(tmp_path):
    settings, client = setup(tmp_path)
    groups = sample_data()
    groups['costs'][0]['aud_amount'] = ''
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    job = client.post('/api/workspaces/formal/analyses', json={'version_id': vid,
        'request_key': 'SIM-MISSING-MULTIPLE', 'context': context(day='2026-10-17')}).json()
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    assert client.get(path).json()['status'] == 'completed'
    result = client.get(path + '/sku?sku=0001').json()
    assert {'COST_UNKNOWN', 'HISTORY_INCOMPLETE', 'STARTING_STOCK'} <= set(result['windows']['30']['reasons'])
    assert result['windows']['30']['profit'] is None
    assert result['windows']['30']['rank'] is None


def test_each_fee_rounds_half_away_from_zero_before_display_profit(tmp_path):
    settings, client = setup(tmp_path)
    groups = sample_data(skus=3)
    for row in groups['inventory']:
        row.update(quantity='1', sellable_quantity='1')
    for row in groups['sales']:
        row['quantity'] = '1'
    for row in groups['costs']:
        amount = {'0001': {'p': '0.015', 'c_buy': '0.005', 'c_inbound': '0.005'},
                  '0002': {'c_buy': '0.005', 'c_inbound': '0.005'},
                  '0003': {'c_buy': '-0.005'}}[row['sku']].get(row['item'], '0')
        row.update(aud_amount=amount, original_value=amount)
        if amount.startswith('-'):
            row['net_basis'] = 'SIMULATED verified net rebate mapping, no double deduction'
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    job = client.post('/api/workspaces/formal/analyses', json={'version_id': vid,
        'request_key': 'SIM-ROUNDING', 'context': context(['0001','0002','0003'])}).json()
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    expected = {'0001': ('0.00','1','200'), '0002': ('-0.02','-1','100'), '0003': ('0.01','1','200')}
    for sku, (profit, numerator, denominator) in expected.items():
        w = client.get(path + '/sku', params={'sku':sku}).json()['windows']['30']
        assert w['profit']['display'] == profit
        assert (w['unrounded_profit']['numerator'], w['unrounded_profit']['denominator']) == (numerator, denominator)
    assert client.get(path + '/sku?sku=0003').json()['windows']['30']['costs']['c_buy']['display'] == '-0.01'


def test_same_business_inputs_recompute_identically_and_obey_daily_conservation(tmp_path):
    settings, client = setup(tmp_path)
    vid = upload(client, csv_payload(prd_examples()))
    run_once(settings)
    paths = []
    for key, skus in [('SIM-ONE', ['D','C','B','A','J','I']), ('SIM-TWO',['A','B','C','D','I','J'])]:
        response = client.post('/api/workspaces/formal/analyses', json={
            'version_id':vid, 'request_key':key, 'context':context(skus)}).json()
        paths.append(f"/api/workspaces/formal/analyses/{response['id']}")
        worker(settings)
    assert client.get(paths[0]).json()['fingerprint'] == client.get(paths[1]).json()['fingerprint']
    def f(value):
        return Fraction(int(value['numerator']), int(value['denominator']))
    for sku in ['A','B','C','D','I','J']:
        detail = client.get(paths[0] + '/sku', params={'sku':sku}).json()
        assert detail == client.get(paths[1] + '/sku', params={'sku':sku}).json()
        for day in detail['trajectory']:
            assert f(day['opening']) + f(day['supply']) == f(day['sold']) + f(day['remaining'])
            assert f(day['sold']) <= f(day['demand'])
            assert f(day['unmet']) == f(day['demand']) - f(day['sold'])
        for w in detail['windows'].values():
            assert f(w['sold']) + f(w['remaining']) == f(w['available'])
        assert f(detail['windows']['7']['sold']) <= f(detail['windows']['30']['sold'])


def test_ties_use_exact_ratios_then_exact_sales_then_unicode_sku(tmp_path):
    settings, client = setup(tmp_path)
    names = ['A','Z','vol-high','vol-low','0001','a','中']
    rename = dict(zip([f'{i:04}' for i in range(1,8)], names))
    groups = sample_data(skus=7)
    counters = dict.fromkeys(names, 0)
    for rows in groups.values():
        for row in rows:
            if 'sku' in row:
                row['sku'] = rename[row['sku']]
    for row in groups['sales']:
        row['quantity'] = str(2 if row['sku'] == 'vol-high' else 1) if counters[row['sku']] == 0 else '0'
        counters[row['sku']] += 1
    for row in groups['inventory']:
        amount = {'A':10002, 'Z':10001, 'vol-high':4}.get(row['sku'],2)
        row.update(quantity=str(amount),sellable_quantity=str(amount))
    for row in groups['costs']:
        row.update(original_value='0',aud_amount='0')
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    job = client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-TIES','context':context(names)}).json()
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    results = client.get(path + '/results?window=30').json()['results']
    assert [v['sku'] for v in results] == ['vol-high','0001','a','vol-low','中','Z','A']
    assert results[-1]['windows']['30']['sell_through']['display'] == results[-2]['windows']['30']['sell_through']['display'] == '0.01%'


def test_unknown_cost_conflicted_inventory_and_all_deferred_are_complete_business_results(tmp_path):
    settings, client = setup(tmp_path)
    groups = sample_data(skus=3)
    groups['costs'][8+1]['aud_amount'] = ''
    duplicate = deepcopy(groups['inventory'][2])
    duplicate.update(record_id='SIM-CONFLICT',location='transit',sellable_quantity='0')
    groups['inventory'].append(duplicate)
    vid = upload(client,csv_payload(groups))
    run_once(settings)
    for key, names, ranked in [('SIM-MIXED',['0001','0002','0003'],1),('SIM-ALL-DEFERRED',['0002','0003'],0)]:
        job = client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':key,'context':context(names)}).json()
        worker(settings)
        path=f"/api/workspaces/formal/analyses/{job['id']}"
        assert client.get(path).json()['status']=='completed'
        page=client.get(path+'/results').json()
        assert page['total']==len(names) and page['ranked']==ranked
        missing=client.get(path+'/sku?sku=0002').json()['windows']['30']
        assert missing['profit'] is None and missing['rank'] is None
        assert missing['sold']['display']=='58.00'
        conflict=client.get(path+'/sku?sku=0003').json()['windows']['30']
        assert 'STOCK_OVERLAP' in conflict['reasons'] and conflict['sold'] is None


def test_unknown_future_date_keeps_known_stock_and_new_date_cannot_reuse_old_context(tmp_path):
    settings,client=setup(tmp_path)
    groups=sample_data()
    stock=groups['inventory'][0]
    groups['inventory'].append({**stock,'record_id':'SIM-PLAN','record_type':'plan','stock_ref':stock['record_id'],
        'quantity':'10','arrival_date':'2026-10-20','available_date':'','plan_basis':'SIMULATED unknown date'})
    vid=upload(client,csv_payload(groups))
    run_once(settings)
    paths=[]
    for key,day in [('SIM-ORIGINAL','2026-10-16'),('SIM-NEXT-DATE','2026-10-17')]:
        job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':key,'context':context(day=day)}).json()
        worker(settings)
        paths.append(f"/api/workspaces/formal/analyses/{job['id']}")
    original=client.get(paths[0]+'/sku?sku=0001').json()['windows']['30']
    new=client.get(paths[1]+'/sku?sku=0001').json()['windows']['30']
    assert original['sold']['display']=='58.00' and not original['deferred']
    assert 'AVAILABLE_UNKNOWN' in original['risks']
    assert {'HISTORY_INCOMPLETE','STARTING_STOCK','COST_WINDOW'} <= set(new['reasons'])
    assert client.get(paths[0]+'/sku?sku=0001').json()['windows']['30']==original


def test_analysis_commands_are_idempotent_scoped_and_role_checked(tmp_path):
    from fastapi.testclient import TestClient
    from selection_agent.app import create_app
    from selection_agent.admin import create_user
    from selection_agent.db import Database
    from tests.test_session import ORIGIN,PASSWORD
    settings,client=setup(tmp_path)
    vid=upload(client,csv_payload(sample_data()))
    run_once(settings)
    body={'version_id':vid,'request_key':'SIM-SAME-COMMAND','context':context()}
    first=client.post('/api/workspaces/formal/analyses',json=body)
    assert first.status_code==202
    assert client.post('/api/workspaces/formal/analyses',json=body).json()['id']==first.json()['id']
    assert client.post('/api/workspaces/formal/analyses',json={**body,'context':context(day='2026-10-17')}).status_code==409
    path=f"/api/workspaces/formal/analyses/{first.json()['id']}"
    assert TestClient(create_app(settings),base_url=ORIGIN).get(path).status_code==401
    client.post('/api/session/scope',json={'scope':'test'})
    assert client.get(path).status_code==409
    assert client.get(path.replace('/formal/','/test/')).status_code==404
    assert client.post('/api/workspaces/test/analyses',json=body).status_code==404
    create_user(Database(settings),'SIM_supervisor',PASSWORD,'supervisor',['test'])
    login=client.post('/api/session/login',json={'username':'SIM_supervisor','password':PASSWORD}).json()
    client.headers['X-CSRF-Token']=login['csrf_token']
    assert client.post('/api/workspaces/test/analyses',json=body).status_code==403


def test_zero_proven_supply_keeps_zero_sales_and_known_fees_with_missing_history(tmp_path):
    settings, client = setup(tmp_path)
    groups = sample_data()
    groups['inventory'][0].update(quantity='0', sellable_quantity='0')
    groups['sales'].pop()
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    job = client.post('/api/workspaces/formal/analyses', json={
        'version_id': vid, 'request_key': 'SIM-ZERO-SUPPLY-MISSING-HISTORY', 'context': context()}).json()
    worker(settings)
    detail = client.get(f"/api/workspaces/formal/analyses/{job['id']}/sku?sku=0001").json()
    for h in ('7', '30'):
        w = detail['windows'][h]
        assert w['sold']['display'] == '0.00'
        assert w['profit']['display'] == f'-{h}.00'
        assert all(v['display'] == '0.00' for k, v in w['costs'].items() if k != 'w')
        assert w['demand'] is None and w['unmet'] is None
        assert w['deferred'] and {'HISTORY_INCOMPLETE', 'NO_SUPPLY'} <= set(w['reasons'])


def test_simulated_field_in_used_cost_or_supply_marks_the_result(tmp_path):
    # Other values are declared actual only to isolate synthetic provenance propagation.
    for kind, field in [('costs', 'aud_amount'), ('inventory', 'available_date')]:
        settings, client = setup(tmp_path / kind)
        groups = sample_data()
        for rows in groups.values():
            for row in rows:
                row['nature'] = 'actual'
        if kind == 'inventory':
            stock = groups['inventory'][0]
            groups['inventory'].append({**stock, 'record_id': 'SIM-PLAN', 'record_type': 'plan',
                'stock_ref': stock['record_id'], 'quantity': '10', 'available_date': '2026-10-20',
                'plan_basis': 'SIMULATED provenance propagation'})
        groups[kind][-1 if kind == 'inventory' else 0]['field_natures'] = json.dumps({field: 'simulated'})
        vid = upload(client, csv_payload(groups))
        run_once(settings)
        job = client.post('/api/workspaces/formal/analyses', json={
            'version_id': vid, 'request_key': 'SIM-FIELD-PROVENANCE', 'context': context()}).json()
        worker(settings)
        w = client.get(f"/api/workspaces/formal/analyses/{job['id']}/sku?sku=0001").json()['windows']['30']
        assert not w['deferred'], w['reasons']
        assert 'SIMULATED_INPUT' in w['risks']


def test_full_scope_results_and_fingerprint_match_between_csv_and_xlsx(tmp_path):
    from selection_agent.samples import write_workbook
    settings, client = setup(tmp_path)
    groups = sample_data(skus=100, days=90)
    for index in range(900):
        row = deepcopy(groups['inventory'][index % 100])
        row.update(record_id=f'SIM-EXTRA-{index}', coverage_refs=f'SIM-EXTRA-LOT-{index}', quantity='0', sellable_quantity='0')
        groups['inventory'].append(row)
    workbook = tmp_path / 'SIM-load.xlsx'
    write_workbook(workbook, groups)
    fingerprints = []
    for name, files in [('csv', csv_payload(groups)), ('xlsx', [('SIM-load.xlsx', 'workbook', workbook.read_bytes())])]:
        vid = upload(client, files)
        validation_started=time.perf_counter()
        assert run_once(settings)
        validation_seconds=time.perf_counter()-validation_started
        started = time.perf_counter()
        job = client.post('/api/workspaces/formal/analyses', json={
            'version_id': vid, 'request_key': f'SIM-LOAD-{name}', 'context': context([f'{i:04}' for i in range(1, 101)])}).json()
        worker(settings)
        path = f"/api/workspaces/formal/analyses/{job['id']}"
        state = client.get(path).json()
        assert state['status'] == 'completed' and state['completed_skus'] == state['total_skus'] == 100
        records = []
        for offset in range(0, 100, 20):
            page = client.get(path + '/results', params={'window': 30, 'offset': offset}).json()
            assert page['total'] == page['ranked'] == 100 and page['deferred'] == 0
            records.extend(page['results'])
        assert [r['sku'] for r in records] == [f'{i:04}' for i in range(1, 101)]
        assert [r['windows']['30']['rank'] for r in records] == list(range(1, 101))
        assert all(r['windows']['30']['sold']['display'] == '60.00' and r['windows']['30']['profit']['display'] == '510.00' for r in records)
        assert len(client.get(path + '/sku?sku=0100').json()['trajectory']) == 30
        fingerprints.append(state['fingerprint'])
        finished=time.perf_counter()
        assert state['timing']['precheck_and_execution_seconds'] is not None
        print(json.dumps({'format': name,'validation_seconds_monotonic':round(validation_seconds,3),
            'validation_to_full_read_seconds':round(finished-validation_started,3),
            'analysis_submit_to_full_read_seconds':round(finished-started,3),'skus':len(records),'fingerprint':state['fingerprint']}))
    assert fingerprints[0] == fingerprints[1]


def test_v2_templates_are_equivalent_and_stock_cannot_silently_use_plan_timestamp(tmp_path):
    from pathlib import Path
    from selection_agent.import_contract import FIELDS_V2
    settings, client = setup(tmp_path)
    directory = Path(__file__).resolve().parents[1] / 'templates/selection-v2'
    files = [(p.name, p.stem, p.read_bytes()) for p in sorted(directory.glob('*.csv'))]
    fingerprints = []
    for name, payload in [('csv', files), ('xlsx', [('simulated.xlsx', 'workbook', (directory / 'simulated.xlsx').read_bytes())])]:
        vid = upload(client, payload, contract_version='selection-input-v2')
        assert run_once(settings)
        job = client.post('/api/workspaces/formal/analyses', json={
            'version_id': vid, 'request_key': f'SIM-V2-{name}', 'context': context()}).json()
        worker(settings)
        path = f"/api/workspaces/formal/analyses/{job['id']}"
        state = client.get(path).json()
        assert state['status'] == 'completed'
        detail = client.get(path + '/sku?sku=0001').json()
        assert detail['supply_dates'][0]['available_day'] == '2026-10-23'
        assert detail['windows']['7']['sold']['display'] == '0.00'
        fingerprints.append(state['fingerprint'])
    assert fingerprints[0] == fingerprints[1]
    groups = sample_data()
    groups['inventory'][0]['available_at'] = '2026-10-22T12:00:00+11:00'
    vid = upload(client, csv_payload(groups, FIELDS_V2), contract_version='selection-input-v2')
    assert run_once(settings)
    version = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert version['deferred_skus'] == ['0001']
    assert any(p['code'] == 'VALUE' and p['field'] == 'available_at' for p in version['issues'])
