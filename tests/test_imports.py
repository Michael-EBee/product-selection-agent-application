"""Import acceptance through HTTP and the persistent worker entry point; synthetic only."""
import csv
import io
import json
from copy import deepcopy
import pytest
from zipfile import ZipFile, ZIP_DEFLATED
import time

from fastapi.testclient import TestClient

from selection_agent.admin import create_user
from selection_agent.app import create_app
from selection_agent.config import Settings
from selection_agent.db import Database, migrate
from tests.test_session import ORIGIN, PASSWORD


def csv_payload(groups, fields=None):
    from selection_agent.import_contract import FIELDS
    fields = fields or FIELDS
    files = []
    for group, rows in groups.items():
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=fields[group])
        writer.writeheader()
        writer.writerows(rows)
        files.append((f'{group}.csv', group, stream.getvalue().encode('utf-8')))
    return files


def setup(tmp_path, **options):
    settings = Settings(data_dir=tmp_path, **options)
    migrate(settings)
    create_user(Database(settings), "importer", PASSWORD, "selector", ["formal", "test"])
    client = TestClient(create_app(settings), base_url=ORIGIN)
    identity = client.post('/api/session/login', json={'username': 'importer', 'password': PASSWORD},
                           headers={'Origin': ORIGIN}).json()
    client.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': identity['csrf_token']})
    return settings, client


def upload(client, files, scope='formal', contract_version='selection-input-v1'):
    body = {'files': [{'name': name, 'size': len(content), 'kind': kind} for name, kind, content in files]}
    if contract_version != 'selection-input-v1':
        body['contract_version'] = contract_version
    response = client.post(f'/api/workspaces/{scope}/versions', json=body)
    assert response.status_code == 201, response.text
    version = response.json()
    for attachment, (_, _, content) in zip(version['files'], files):
        response = client.put(f"/api/workspaces/{scope}/versions/{version['id']}/files/{attachment['id']}", content=content)
        assert response.status_code == 200, response.text
    response = client.post(f"/api/workspaces/{scope}/versions/{version['id']}/complete")
    assert response.status_code == 202, response.text
    return version['id']


def test_five_csv_files_become_an_immutable_version_with_private_originals(tmp_path):
    settings, client = setup(tmp_path)
    files = [(f'{g}.csv', g, f'record_id\nSIM-{g}\n'.encode())
             for g in ('products', 'sales', 'inventory', 'costs', 'sources')]
    version_id = upload(client, files)
    from selection_agent.worker import run_once
    assert run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{version_id}').json()
    assert detail['status'] == 'invalid'
    assert any(p['code'] == 'HEADER' for p in detail['issues'])
    saved = next(f for f in detail['files'] if f['kind'] == 'products')
    original = client.get(f"/api/workspaces/formal/versions/{version_id}/files/{saved['id']}")
    assert original.content == files[0][2]
    assert original.headers['content-disposition'].startswith('attachment;')
    assert saved['complete'] and saved['received_size'] == len(original.content)
    assert client.put(f"/api/workspaces/formal/versions/{version_id}/files/{saved['id']}", content=b'x').status_code == 409


def test_equivalent_templates_preserve_text_zero_and_source_pending(tmp_path):
    settings, client = setup(tmp_path)
    from selection_agent.samples import write_samples
    from selection_agent.worker import run_once
    directory = tmp_path / 'samples'
    write_samples(directory)
    csv_files = [(p.name, p.stem, p.read_bytes()) for p in directory.glob('*.csv')]
    csv_id = upload(client, csv_files)
    xlsx_id = upload(client, [('simulated.xlsx', 'workbook', (directory / 'simulated.xlsx').read_bytes())])
    assert run_once(settings) and run_once(settings)
    csv_version = client.get(f'/api/workspaces/formal/versions/{csv_id}').json()
    xlsx_version = client.get(f'/api/workspaces/formal/versions/{xlsx_id}').json()
    assert csv_version['status'] == xlsx_version['status'] == 'ready'
    assert csv_version['fingerprint'] == xlsx_version['fingerprint']
    assert csv_version['counts']['sales'] == 30
    assert csv_version['deferred_skus'] == []
    assert all(s['verification'] == 'pending' for s in csv_version['sources'])
    records = client.get(f'/api/workspaces/formal/versions/{csv_id}/records/products').json()['records']
    assert records[0]['values']['sku'] == '0001'
    sales = client.get(f'/api/workspaces/formal/versions/{csv_id}/records/sales').json()['records']
    assert sales[0]['values']['quantity'] == '0'
    # A second upload is a new immutable version, not an accumulating merge.
    again = upload(client, csv_files)
    assert again not in {csv_id, xlsx_id}
    assert client.get(f'/api/workspaces/formal/versions/{csv_id}').json()['counts']['sales'] == 30


def test_context_report_is_bound_to_date_timezone_scope_and_assumptions(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    version_id = upload(client, csv_payload(sample_data()))
    run_once(settings)
    path = f'/api/workspaces/formal/versions/{version_id}/context-checks'
    body = {'evaluation_date': '2026-10-16', 'timezone': 'Australia/Sydney', 'skus': ['0001'],
            'history_sources': {'0001': ['SIM-SOURCE']}, 'assumptions': {}}
    first = client.post(path, json=body)
    assert first.status_code == 201, first.text
    assert first.json()['issues'] == []
    second = client.post(path, json={**body, 'evaluation_date': '2026-10-17'})
    assert second.status_code == 201
    codes = {p['code'] for p in second.json()['issues']}
    assert {'HISTORY_INCOMPLETE', 'STARTING_STOCK', 'COST_WINDOW'} <= codes
    assert second.json()['id'] != first.json()['id']
    reports = client.get(path).json()
    assert len(reports) == 2
    by_id = {r['id']: r for r in reports}
    assert by_id[first.json()['id']]['context']['evaluation_date'] == '2026-10-16'
    assert by_id[second.json()['id']]['context']['evaluation_date'] == '2026-10-17'
    assert client.get(f'/api/workspaces/formal/versions/{version_id}').json()['status'] == 'ready'


def test_stock_overlap_compares_the_instant_across_offsets(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    other = deepcopy(groups['inventory'][0])
    other.update(record_id='I-DUP', location='transit', sellable_quantity='0', snapshot_at='2026-10-15T13:00:00+00:00')
    groups['inventory'].append(other)
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert detail['status'] == 'ready'
    assert '0001' in detail['deferred_skus']
    assert 'STOCK_OVERLAP' in {p['code'] for p in detail['issues']}


def test_private_files_templates_and_scope_are_checked_by_the_server(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    files = csv_payload(sample_data())
    files.append(('SIM-evidence.html', 'attachment', b'<script>SIMULATED</script>'))
    vid = upload(client, files)
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    f = next(f for f in detail['files'] if f['kind'] == 'attachment')
    path = f"/api/workspaces/formal/versions/{vid}/files/{f['id']}"
    assert TestClient(create_app(settings), base_url=ORIGIN).get(path).status_code == 401
    assert client.get(path).headers['content-type'] == 'application/octet-stream'
    assert client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': '../outside.csv', 'size': 0, 'kind': 'products'}]}).status_code == 422
    assert client.get('/api/workspaces/formal/templates/template.xlsx').status_code == 200
    client.post('/api/session/scope', json={'scope': 'test'})
    assert client.get(path).status_code == 409
    assert client.get(path.replace('/formal/', '/test/')).status_code == 404
    assert client.get('/api/workspaces/test/versions').json()['total'] == 0
    create_user(Database(settings), 'supervisor', PASSWORD, 'supervisor', ['test'])
    login = client.post('/api/session/login', json={'username': 'supervisor', 'password': PASSWORD}).json()
    client.headers['X-CSRF-Token'] = login['csrf_token']
    assert client.post('/api/workspaces/test/versions', json={'files': [
        {'name': 'x.csv', 'size': 0, 'kind': 'products'}]}).status_code == 403


@pytest.mark.parametrize('case,code', [
    ('formula', 'ACTIVE_CONTENT'), ('external', 'ACTIVE_CONTENT'), ('macro', 'ACTIVE_CONTENT'),
    ('entity', 'XLSX_PARSE'), ('zip_bomb', 'ZIP_LIMIT'), ('sparse', 'DIMENSION_LIMIT'),
    ('bad_utf8', 'CSV_PARSE'), ('missing_group', 'GROUPS'), ('bad_row', 'ROW_WIDTH'),
])
def test_unparseable_or_active_input_is_file_failure_without_published_records(tmp_path, case, code):
    from selection_agent.samples import sample_data, write_workbook
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    if case in {'bad_utf8', 'missing_group', 'bad_row'}:
        files = csv_payload(groups)
        if case == 'bad_utf8':
            files[0] = ('products.csv', 'products', b'\xff\xfe')
        elif case == 'missing_group':
            files = files[:-1]
        else:
            files[0] = (files[0][0], files[0][1], files[0][2] + b'SIM\n')
    else:
        if case == 'formula':
            groups['products'][0]['title'] = '=1+1'
        path = tmp_path / 'SIM.xlsx'
        write_workbook(path, groups)
        if case != 'formula':
            content = io.BytesIO()
            with ZipFile(path) as original, ZipFile(content, 'w', ZIP_DEFLATED) as updated:
                for member in original.infolist():
                    data = original.read(member)
                    if case == 'sparse' and member.filename == 'xl/worksheets/sheet1.xml':
                        data = data.replace(b'A2', b'A50002')
                    updated.writestr(member.filename, data)
                if case == 'external':
                    updated.writestr('SIM.rels', '<Relationships><Relationship TargetMode="External" Target="https://invalid.example"/></Relationships>')
                if case == 'macro':
                    updated.writestr('xl/vbaProject.bin', b'SIM')
                if case == 'entity':
                    updated.writestr('SIM.xml', '<!DOCTYPE x [<!ENTITY xx "SIM">]><x>&xx;</x>')
                if case == 'zip_bomb':
                    updated.writestr('SIM.xml', 'x' * 2_000_000)
            path.write_bytes(content.getvalue())
        files = [('SIM.xlsx', 'workbook', path.read_bytes())]
    vid = upload(client, files)
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert detail['status'] == 'invalid', detail
    assert code in {p['code'] for p in detail['issues']}
    assert detail['counts'] == {}
    assert client.get(f'/api/workspaces/formal/versions/{vid}/records/products').status_code == 409


def test_sku_failures_zero_unknown_and_legal_batch_splits_remain_separate(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data(skus=2)
    groups['products'][0]['title'] = ''
    groups['costs'][5]['aud_amount'] = ''  # an explicit original zero doesn't fill an unknown normalized amount
    stock = deepcopy(groups['inventory'][1])
    stock.update(record_id='I-SPLIT', coverage_refs='LOT-0002-B', location='transit', sellable_quantity='0')
    groups['inventory'].append(stock)
    plan = deepcopy(stock)
    plan.update(record_id='PLAN-0002', record_type='plan', stock_ref='I-SPLIT', quantity='10',
                plan_basis='SIMULATED ten units of the referenced lot', arrival_date='2026-10-17', available_date='')
    groups['inventory'].append(plan)
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert detail['status'] == 'ready'
    assert detail['deferred_skus'] == ['0001']
    codes = {p['code'] for p in detail['issues']}
    assert {'TITLE_MISSING', 'COST_UNKNOWN', 'AVAILABLE_UNKNOWN'} <= codes
    assert 'STOCK_OVERLAP' not in codes
    assert detail['counts']['inventory'] == 4


def test_reception_total_limit_partial_bytes_restart_and_disk_reserve(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    vid = upload(client, csv_payload(sample_data()))
    run_once(settings)
    existing = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    response = client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'a.csv', 'size': 5_000_001, 'kind': 'products'},
        {'name': 'evidence.bin', 'size': 5_000_000, 'kind': 'attachment'}]})
    assert response.status_code == 413
    partial = client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'SIM.bin', 'size': 5, 'kind': 'attachment'}]}).json()
    file_id = partial['files'][0]['id']
    path = f"/api/workspaces/formal/versions/{partial['id']}"
    assert client.put(path + f'/files/{file_id}', content=b'SIM').status_code == 503
    detail = client.get(path).json()
    assert detail['status'] == 'interrupted'
    assert detail['files'][0]['received_size'] == 3
    assert not detail['files'][0]['complete']
    assert client.get(path + f'/files/{file_id}').content == b'SIM'
    waiting = client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'SIM-empty.csv', 'size': 5, 'kind': 'products'}]}).json()
    with TestClient(create_app(settings), base_url=ORIGIN) as restarted:
        restarted.cookies.update(client.cookies)
        assert restarted.get(f"/api/workspaces/formal/versions/{waiting['id']}").json()['status'] == 'interrupted'
    constrained = create_app(Settings(data_dir=tmp_path, import_reserve_bytes=10**30))
    full = TestClient(constrained, base_url=ORIGIN)
    full.cookies.update(client.cookies)
    full.headers.update(client.headers)
    assert full.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'SIM.csv', 'size': 1, 'kind': 'products'}]}).status_code == 503
    assert full.get(f'/api/workspaces/formal/versions/{vid}').json()['fingerprint'] == existing['fingerprint']


def test_multiple_snapshots_cannot_allocate_the_same_goods_again(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    first = groups['inventory'][0]
    first.update(location='origin', sellable_quantity='0')
    prior = {**first, 'record_id': 'I-OLD', 'snapshot_at': '2026-10-15T00:00:00+11:00'}
    groups['inventory'].append(prior)
    for rid, parent in [('PLAN-A', first), ('PLAN-B', prior)]:
        groups['inventory'].append({**parent, 'record_id': rid, 'record_type': 'plan',
            'stock_ref': parent['record_id'], 'quantity': '60', 'available_date': '2026-10-17', 'plan_basis': 'SIMULATED'})
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert '0001' in detail['deferred_skus']
    assert 'PLAN_SNAPSHOT_AMBIGUOUS' in {p['code'] for p in detail['issues']}


def test_source_identifiers_use_full_scope_and_source_defects_defer_known_skus(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data(skus=2)
    other_source = {**groups['sources'][0], 'record_id': 'SIM-SOURCE-ROW-2', 'source_id': 'SIM-SOURCE-2', 'seller': 'SIM-OTHER-SELLER'}
    groups['sources'].append(other_source)
    groups['products'][1].update(source_id='SIM-SOURCE-2', source_product_id='SIM-0001')
    for row in groups['sales']:
        if row['sku'] == '0002':
            row.update(source_id='SIM-SOURCE-2', source_product_id='SIM-0001')
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    assert client.get(f'/api/workspaces/formal/versions/{vid}').json()['deferred_skus'] == []
    # Exact affected SKU is known through all rows referencing this source; don't discard the other SKU.
    groups['sources'][1]['seller'] = ''
    broken = upload(client, csv_payload(groups))
    run_once(settings)
    result = client.get(f'/api/workspaces/formal/versions/{broken}').json()
    assert result['status'] == 'ready'
    assert result['deferred_skus'] == ['0002']


def test_both_formats_accept_the_full_fixed_import_load_without_losing_rows(tmp_path):
    from selection_agent.samples import sample_data, write_workbook
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data(skus=100, days=90)
    for index in range(900):
        row = deepcopy(groups['inventory'][index % 100])
        row.update(record_id=f'SIM-EXTRA-{index}', coverage_refs=f'SIM-EXTRA-LOT-{index}', quantity='0', sellable_quantity='0')
        groups['inventory'].append(row)
    path = tmp_path / 'SIM-load.xlsx'
    write_workbook(path, groups)
    fingerprints = []
    for format_name, files in [('csv', csv_payload(groups)), ('xlsx', [('SIM-load.xlsx', 'workbook', path.read_bytes())])]:
        size = sum(len(content) for _, _, content in files)
        assert size < 10_000_000
        vid = upload(client, files)
        started = time.perf_counter()
        assert run_once(settings)
        detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
        elapsed = time.perf_counter() - started
        assert detail['status'] == 'ready', detail['issues']
        assert detail['deferred_skus'] == []
        assert detail['counts'] == {'products': 100, 'sales': 9000, 'inventory': 1000, 'costs': 800, 'sources': 1}
        # Pagination must expose the final row instead of silently returning only a prefix.
        tail = client.get(f'/api/workspaces/formal/versions/{vid}/records/sales?offset=8900').json()
        assert tail['total'] == 9000 and len(tail['records']) == 100
        assert tail['records'][-1]['values']['record_id'] == 'S-0100-89'
        fingerprints.append(detail['fingerprint'])
        print(json.dumps({'format': format_name, 'bytes': size, 'validation_to_visible_seconds': round(elapsed, 3), 'counts': detail['counts']}))
    assert fingerprints[0] == fingerprints[1]


def test_context_rejects_a_plan_tied_to_an_unselected_historical_snapshot(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    old = {**groups['inventory'][0], 'record_id': 'I-OLD', 'snapshot_at': '2026-10-15T00:00:00+11:00'}
    plan = {**old, 'record_id': 'PLAN', 'record_type': 'plan', 'stock_ref': 'I-OLD',
            'quantity': '10', 'available_date': '2026-10-17', 'plan_basis': 'SIMULATED'}
    groups['inventory'] += [old, plan]
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    assert client.get(f'/api/workspaces/formal/versions/{vid}').json()['deferred_skus'] == []
    report = client.post(f'/api/workspaces/formal/versions/{vid}/context-checks', json={
        'evaluation_date': '2026-10-16', 'timezone': 'Australia/Sydney', 'skus': ['0001'],
        'history_sources': {'0001': ['SIM-SOURCE']}, 'assumptions': {}})
    assert report.status_code == 201
    assert 'PLAN_STARTING_STOCK' in {p['code'] for p in report.json()['issues']}


def test_starting_adjustment_rechecks_unallocated_physical_quantity(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    stock = groups['inventory'][0]
    stock.update(snapshot_at='2026-10-15T00:00:00+11:00', quantity='100', sellable_quantity='50',
                 adjustment_at='2026-10-16T00:00:00+11:00', adjustment_quantity='90', adjustment_basis='SIMULATED reviewed q0')
    groups['inventory'].append({**stock, 'record_id': 'PLAN', 'record_type': 'plan', 'stock_ref': stock['record_id'],
                               'quantity': '50', 'available_date': '2026-10-17', 'plan_basis': 'SIMULATED'})
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    report = client.post(f'/api/workspaces/formal/versions/{vid}/context-checks', json={
        'evaluation_date': '2026-10-16', 'timezone': 'Australia/Sydney', 'skus': ['0001'],
        'history_sources': {'0001': ['SIM-SOURCE']}, 'assumptions': {}})
    assert report.status_code == 201
    assert 'PLAN_ALLOCATION_CONTEXT' in {p['code'] for p in report.json()['issues']}


@pytest.mark.parametrize('field', ['quantity', 'sellable_quantity', 'snapshot_at', 'adjustment_quantity', 'adjustment_at'])
def test_estimated_starting_quantities_and_timestamps_cannot_be_stock_facts(tmp_path, field):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    groups['inventory'][0].update(adjustment_at='2026-10-16T00:00:00+11:00', adjustment_quantity='90',
        adjustment_basis='SIMULATED', field_natures=json.dumps({field: 'plan'}))
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    result = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert result['deferred_skus'] == ['0001']
    assert any(p['code'] == 'FACT_NATURE' and p['field'] == field for p in result['issues'])


def test_nonoverlapping_history_reports_cover_thirty_days_together(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    groups['sources'][0]['period_end'] = '2026-09-30'
    second = {**groups['sources'][0], 'record_id': 'SOURCE-2-ROW', 'source_id': 'SOURCE-2',
              'period_start': '2026-10-01', 'period_end': '2026-10-15'}
    groups['sources'].append(second)
    for row in groups['sales']:
        if row['sales_date'] >= '2026-10-01':
            row['source_id'] = 'SOURCE-2'
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    assert client.get(f'/api/workspaces/formal/versions/{vid}').json()['deferred_skus'] == []
    report = client.post(f'/api/workspaces/formal/versions/{vid}/context-checks', json={
        'evaluation_date': '2026-10-16', 'timezone': 'Australia/Sydney', 'skus': ['0001'],
        'history_sources': {'0001': ['SIM-SOURCE', 'SOURCE-2']}, 'assumptions': {}})
    assert report.status_code == 201
    assert report.json()['issues'] == []


def test_conflicting_starting_evidence_at_the_same_instant_is_deferred(tmp_path):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    groups['inventory'][0].update(adjustment_at='2026-10-15T13:00:00+00:00', adjustment_quantity='50',
                                  adjustment_basis='SIMULATED conflicting q0')
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    detail = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert detail['deferred_skus'] == ['0001']
    assert 'ADJUSTMENT_CONFLICT' in {p['code'] for p in detail['issues']}


@pytest.mark.parametrize('selection,partitioned,deferred', [('use', False, True), ('use', True, False), ('reference', False, False)])
def test_overlapping_sales_need_explicit_disjoint_evidence_or_reference_selection(tmp_path, selection, partitioned, deferred):
    from selection_agent.samples import sample_data
    from selection_agent.worker import run_once
    settings, client = setup(tmp_path)
    groups = sample_data()
    duplicates = []
    for row in groups['sales']:
        other = {**row, 'record_id': row['record_id'] + '-DUP', 'selection': selection}
        if partitioned:
            row.update(partition='SIM-LEFT', disjoint_basis='SIMULATED disjoint order sets')
            other.update(partition='SIM-RIGHT', disjoint_basis='SIMULATED disjoint order sets')
        duplicates.append(other)
    groups['sales'] += duplicates
    vid = upload(client, csv_payload(groups))
    run_once(settings)
    result = client.get(f'/api/workspaces/formal/versions/{vid}').json()
    assert result['status'] == 'ready'
    assert result['counts']['sales'] == 60
    assert ('0001' in result['deferred_skus']) is deferred
    assert ('SALES_OVERLAP' in {p['code'] for p in result['issues']}) is deferred


def test_exact_total_byte_limit_includes_opaque_source_attachments(tmp_path):
    _, client = setup(tmp_path)
    payload = b'SIMULATED' + b'x' * (10_000_000 - 9)
    version = client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'SIM-only-evidence.bin', 'size': len(payload), 'kind': 'attachment'}]}).json()
    path = f"/api/workspaces/formal/versions/{version['id']}/files/{version['files'][0]['id']}"
    response = client.put(path, content=payload)
    assert response.status_code == 200
    assert response.json()['received_size'] == 10_000_000
    assert response.json()['complete']
    assert len(client.get(path).content) == 10_000_000
    too_large = client.post('/api/workspaces/formal/versions', json={'files': [
        {'name': 'SIM-too-large.bin', 'size': 10_000_001, 'kind': 'attachment'}]})
    assert too_large.status_code == 413
    assert too_large.json()['code'] == 'upload_too_large'
