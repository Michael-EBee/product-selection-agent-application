"""Task 04 through the scoped HTTP interface and separate worker; synthetic only."""
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
import pytest

from selection_agent.samples import mixed_sample_data as mixed_inputs
from selection_agent.worker import run_once
from tests.test_imports import setup, upload, csv_payload
from tests.test_analysis import context, worker


def analyze(client, settings, groups, key='SIM-NEW', ctx=None):
    vid = upload(client, csv_payload(groups))
    assert run_once(settings)
    ctx = ctx or context(['0001', '0002'])
    ctx['history_sources']['0002'] = ['SIM-US']
    response = client.post('/api/workspaces/formal/analyses', json={'version_id': vid, 'request_key': key, 'context': ctx})
    assert response.status_code == 202, response.text
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{response.json()['id']}"
    assert client.get(path).json()['status'] == 'completed'
    return path


def factor(value='0.5', nature='simulated'):
    return {'value': value, 'nature': nature, 'basis': 'SIMULATED explicit cross-market assumption'}


def test_new_listing_uses_explicit_factor_and_has_its_own_rank_in_the_same_analysis(tmp_path):
    settings, client = setup(tmp_path)
    ctx = context(['0001', '0002'])
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, mixed_inputs(), ctx=ctx)
    existing = client.get(path + '/results?kind=listed').json()
    new = client.get(path + '/results?kind=new').json()
    assert existing['total'] == new['total'] == 1
    assert existing['results'][0]['sku'] == '0001'
    result = client.get(path + '/sku?sku=0002').json()
    assert result['recommendation_type'] == 'new'
    assert result['daily_rate']['display'] == '2.00'  # PRD: 4 * 0.5 = 2.
    assert result['demand_basis']['source_daily_rate']['display'] == '4.00'
    assert result['demand_basis']['factor'] == factor()
    assert result['windows']['7']['sold']['display'] == '14.00'
    assert result['windows']['30']['sold']['display'] == '60.00'
    assert result['windows']['30']['profit']['display'] == '510.00'
    assert result['windows']['30']['rank'] == existing['results'][0]['windows']['30']['rank'] == 1
    assert result['windows']['30']['action'] == 'prepare_listing'
    assert {'CROSS_MARKET_UNVERIFIED', 'SOURCE_PENDING', 'SIMULATED_INPUT'} <= set(result['windows']['30']['risks'])
    assert result['inventory_summary'][0]['location'] == 'origin'


def test_rolling_week_reference_does_not_replace_the_thirty_day_baseline(tmp_path):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    history = [r for r in groups['sales'] if r['sku'] == '0001']
    for index, row in enumerate(history):
        row['quantity'] = '4' if index >= 23 else '1' if index >= 9 else '2'
    ctx = context(['0001', '0002'])
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    result = client.get(path + '/sku?sku=0001').json()
    ref = result['history_reference']
    assert ref['timezone'] == 'Australia/Sydney'
    assert (ref['recent_week']['start'], ref['recent_week']['end']) == ('2026-10-09', '2026-10-15')
    assert (ref['previous_week']['start'], ref['previous_week']['end']) == ('2026-10-02', '2026-10-08')
    assert ref['recent_week']['complete'] and ref['previous_week']['complete']
    assert ref['recent_week']['sales']['display'] == '28.00'
    assert ref['previous_week']['sales']['display'] == '7.00'
    assert ref['change_units']['display'] == '21.00'
    assert ref['change_percent']['display'] == '300.00%'
    assert result['daily_rate']['display'] == '2.00'  # PRD 16.2: 60/30, not recent 28/7.
    assert result['windows']['7']['demand']['display'] == '14.00'


@pytest.mark.parametrize('missing', [False, True])
def test_previous_zero_and_missing_days_remain_distinct(tmp_path, missing):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    for row in groups['sales']:
        if row['sku'] == '0001':
            row['quantity'] = '1' if row['sales_date'] >= '2026-10-09' else '0'
    if missing:
        groups['sales'] = [r for r in groups['sales'] if not (r['sku'] == '0001' and r['sales_date'] == '2026-10-10')]
    ctx = context(['0001', '0002'])
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    ref = client.get(path + '/sku?sku=0001').json()['history_reference']
    assert ref['previous_week']['sales']['display'] == '0.00'
    assert ref['change_percent'] is None
    if missing:
        assert ref['recent_week']['sales'] is None
        assert not ref['recent_week']['complete'] and ref['recent_week']['missing_dates'] == ['2026-10-10']
        assert ref['recent_week']['observed_sales']['display'] == '6.00'
        assert ref['change_units'] is None and ref['change_reason'] == 'history_incomplete'
    else:
        assert ref['recent_week']['sales']['display'] == ref['change_units']['display'] == '7.00'
        assert ref['change_reason'] == 'previous_zero'


@pytest.mark.parametrize('value', [None, '0', '0.5'])
def test_missing_factor_never_defaults_and_zero_factor_is_explicit(tmp_path, value):
    settings, client = setup(tmp_path)
    ctx = context(['0001', '0002'])
    if value is not None:
        ctx['assumptions'] = {'0002': factor(value)}
    path = analyze(client, settings, mixed_inputs(), ctx=ctx)
    result = client.get(path + '/sku?sku=0002').json()
    w = result['windows']['30']
    if value is None:
        assert result['daily_rate'] is None and 'DEMAND_FACTOR' in w['reasons']
        assert w['rank'] is None and w['profit'] is None
    elif value == '0':
        assert result['daily_rate']['display'] == w['sold']['display'] == '0.00'
        assert w['profit']['display'] == '-30.00' and w['rank'] == 1
    else:
        assert w['sold']['display'] == '60.00'


@pytest.mark.parametrize('value', ['-1', 'NaN', 'Infinity', ''])
def test_factor_must_be_explicit_finite_nonnegative_text(tmp_path, value):
    settings, client = setup(tmp_path)
    vid = upload(client, csv_payload(mixed_inputs()))
    assert run_once(settings)
    ctx = context(['0002'])
    ctx['history_sources']['0002'] = ['SIM-US']
    ctx['assumptions'] = {'0002': factor(value)}
    assert client.post('/api/workspaces/formal/analyses', json={'version_id': vid, 'request_key': 'SIM-BAD-FACTOR', 'context': ctx}).status_code == 422


@pytest.mark.parametrize('day,start,end,cutoff', [
    ('2026-10-16','2026-09-15','2026-10-14','2026-10-15T09:00:00-04:00'),
    ('2026-10-04','2026-09-03','2026-10-02','2026-10-03T10:00:00-04:00'),
    ('2026-10-05','2026-09-04','2026-10-03','2026-10-04T09:00:00-04:00'),
])
def test_source_business_days_end_before_the_instant_including_sydney_dst(tmp_path, day, start, end, cutoff):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    groups['sources'][1].update(timezone='America/New_York', period_start=start)
    rows = [r for r in groups['sales'] if r['sku'] == '0002']
    for i, row in enumerate(rows):
        row.update(sales_date=(date.fromisoformat(start) + timedelta(days=i)).isoformat(), timezone='America/New_York')
    # A source day still in progress at D must never leak into the baseline.
    groups['sales'].append({**rows[-1], 'record_id': 'SIM-IN-PROGRESS',
        'sales_date': (date.fromisoformat(end) + timedelta(days=1)).isoformat(), 'quantity': '1000'})
    ctx = context(['0001','0002'], day=day)
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    result = client.get(path + '/sku?sku=0002').json()
    ref = result['history_reference']
    assert (ref['thirty_days']['start'], ref['thirty_days']['end'], ref['cutoff']) == (start, end, cutoff)
    assert ref['thirty_days']['sales']['display'] == '120.00'
    assert result['daily_rate']['display'] == '2.00'


def test_foreign_history_cannot_replace_existing_history_or_merge_sellers(tmp_path):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    # Identical source product labels in distinct markets must retain their SKU mapping.
    for group in ('products','sales'):
        for row in groups[group]:
            if row['sku'] == '0002':
                row['source_product_id'] = 'SIM-0001'
    other = deepcopy(groups['sources'][1])
    other.update(source_id='SIM-OTHER-SELLER', record_id='SIM-OTHER-SELLER-ROW', seller='SIM-SELLER-2')
    groups['sources'].append(other)
    ctx = context(['0001','0002'])
    ctx['history_sources']['0001'] = ['SIM-US']
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    existing = client.get(path + '/sku?sku=0001').json()
    assert existing['daily_rate'] is None and 'HISTORY_SCOPE' in existing['windows']['30']['reasons']
    assert client.get(path + '/sku?sku=0002').json()['daily_rate']['display'] == '2.00'
    vid = client.get(path).json()['version_id']
    ctx['history_sources']['0002'] = ['SIM-US','SIM-OTHER-SELLER']
    response = client.post('/api/workspaces/formal/analyses', json={'version_id':vid,'request_key':'SIM-SCOPE-CONFLICT','context':ctx}).json()
    worker(settings)
    mixed = client.get(f"/api/workspaces/formal/analyses/{response['id']}/sku?sku=0002").json()
    assert mixed['daily_rate'] is None and 'HISTORY_SCOPE' in mixed['windows']['30']['reasons']
    assert not mixed['history_reference']['recent_week']['complete']


@pytest.mark.parametrize('available', ['', '2026-10-23'])
def test_origin_and_unknown_or_late_supply_never_become_current_fba(tmp_path, available):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    groups['inventory'][-1]['available_date'] = available
    ctx = context(['0001','0002'])
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    result = client.get(path + '/sku?sku=0002').json()
    assert result['trajectory'][0]['opening']['display'] == '0.00'
    assert result['windows']['7']['sold']['display'] == '0.00'
    assert result['windows']['7']['deferred'] and result['windows']['7']['profit']['display'] == '-7.00'
    if available:
        assert result['windows']['30']['sold']['display'] == '46.00'
    else:
        assert result['windows']['30']['sold']['display'] == '0.00'
        assert 'AVAILABLE_UNKNOWN' in result['windows']['30']['risks']


def test_missing_foreign_exchange_basis_is_traced_and_not_filled(tmp_path):
    settings, client = setup(tmp_path)
    groups = mixed_inputs()
    price = next(r for r in groups['costs'] if r['sku']=='0002' and r['item']=='p')
    price.update(currency='USD', original_value='10', fx_rate='', fx_source='', fx_date='')
    ctx = context(['0001','0002'])
    ctx['assumptions'] = {'0002': factor()}
    path = analyze(client, settings, groups, ctx=ctx)
    detail = client.get(path + '/sku?sku=0002').json()
    w = detail['windows']['30']
    assert w['profit'] is None and w['sold']['display'] == '60.00'
    assert 'FX_REQUIRED' in w['reasons'] and w['rank'] is None
    assert any(p['field']=='fx_source' and p['location']['file']=='costs.csv' for p in w['issues'])
    saved = next(r['values'] for r in detail['evidence'] if r['values']['record_id']==price['record_id'])
    assert saved['currency']=='USD' and saved['original_value']=='10' and saved['fx_source'] is None


def test_each_type_is_filtered_before_pagination_and_missing_title_keeps_sku(tmp_path):
    from selection_agent.samples import sample_data
    settings, client = setup(tmp_path)
    groups = sample_data(skus=42)
    for row in groups['products'][21:]:
        row['listing_status'] = 'new'
    groups['products'][-1]['title'] = ''
    ctx = context([r['sku'] for r in groups['products']])
    ctx['assumptions'] = {r['sku']: factor('1') for r in groups['products'][21:]}
    vid = upload(client, csv_payload(groups))
    assert run_once(settings)
    job = client.post('/api/workspaces/formal/analyses', json={'version_id':vid, 'request_key':'SIM-PAGES','context':ctx}).json()
    worker(settings)
    path = f"/api/workspaces/formal/analyses/{job['id']}"
    assert client.get(path).json()['completed_skus'] == 42
    for kind, first, last in [('listed','0001','0021'),('new','0022','0042')]:
        head = client.get(path+'/results',params={'kind':kind}).json()
        tail = client.get(path+'/results',params={'kind':kind,'offset':20}).json()
        assert head['total']==head['ranked']==tail['total']==21
        assert len(head['results'])==20 and len(tail['results'])==1
        assert head['results'][0]['sku']==first and tail['results'][0]['sku']==last
        assert tail['results'][0]['windows']['30']['rank']==21
    assert client.get(path+'/sku?sku=0042').json()['title']=='0042'
    assert client.get(path+'/results?kind=combined').status_code==422


def test_downloaded_mixed_demo_formats_have_identical_fixed_results(tmp_path):
    from zipfile import ZipFile
    import io
    settings, client = setup(tmp_path)
    csv = client.get('/api/workspaces/formal/templates/mixed-simulated-csv.zip')
    assert csv.status_code==200
    with ZipFile(io.BytesIO(csv.content)) as z:
        files = [(name, Path(name).stem, z.read(name)) for name in z.namelist() if name.endswith('.csv')]
    xlsx = client.get('/api/workspaces/formal/templates/mixed-simulated.xlsx')
    assert xlsx.status_code==200
    fingerprints=[]
    for name, payload in [('csv',files),('xlsx',[('SIM-mixed.xlsx','workbook',xlsx.content)])]:
        vid=upload(client,payload)
        assert run_once(settings)
        ctx=context(['0001','0002'])
        ctx['history_sources']['0002']=['SIM-US']
        ctx['assumptions']={'0002':factor()}
        job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-DEMO-'+name,'context':ctx}).json()
        worker(settings)
        path=f"/api/workspaces/formal/analyses/{job['id']}"
        fingerprints.append(client.get(path).json()['fingerprint'])
        w=client.get(path+'/sku?sku=0002').json()['windows']
        assert (w['7']['sold']['display'], w['7']['profit']['display'])==('0.00','-7.00')
        assert (w['30']['sold']['display'], w['30']['profit']['display'])==('46.00','384.00')
    assert fingerprints[0]==fingerprints[1]
    print('SIM mixed demo business fingerprint:',fingerprints[0])


def test_simulated_assumption_marks_result_even_when_other_fields_are_declared_actual(tmp_path):
    settings, client = setup(tmp_path)
    groups=mixed_inputs()
    for rows in groups.values():
        for row in rows:
            row['nature']='actual'  # Synthetic declarations isolate propagation; these are not real inputs.
    groups['sources'][0]['declaration']=groups['sources'][1]['declaration']='business'
    groups['inventory'][-1]['field_natures']='{"available_date":"plan"}'
    vid=upload(client,csv_payload(groups))
    assert run_once(settings)
    for nature in ('plan','simulated'):
        ctx=context(['0001','0002'])
        ctx['history_sources']['0002']=['SIM-US']
        ctx['assumptions']={'0002':factor(nature=nature)}
        job=client.post('/api/workspaces/formal/analyses',json={'version_id':vid,'request_key':'SIM-NATURE-'+nature,'context':ctx}).json()
        worker(settings)
        w=client.get(f"/api/workspaces/formal/analyses/{job['id']}/sku?sku=0002").json()['windows']['30']
        assert not w['deferred'],w['reasons']
        assert ('SIMULATED_INPUT' in w['risks'])==(nature=='simulated')


@pytest.mark.parametrize('earlier_problem', ['partial_source','invalid_row'])
def test_complete_weeks_survive_problems_outside_their_own_period(tmp_path, earlier_problem):
    settings, client = setup(tmp_path)
    groups=mixed_inputs()
    ctx=context(['0001','0002'])
    ctx['assumptions']={'0002':factor()}
    if earlier_problem=='partial_source':
        recent={**groups['sources'][0], 'record_id':'SIM-RECENT-ROW','source_id':'SIM-RECENT',
                'period_start':'2026-10-02'}
        groups['sources'][0].update(period_end='2026-10-01',completeness='partial')
        groups['sources'].append(recent)
        for row in groups['sales']:
            if row['sku']=='0001' and row['sales_date']>='2026-10-02':
                row['source_id']='SIM-RECENT'
        ctx['history_sources']['0001']=['SIM-SOURCE','SIM-RECENT']
    else:
        groups['sales'][0]['quantity']='-1'
    path=analyze(client,settings,groups,ctx=ctx)
    detail=client.get(path+'/sku?sku=0001').json()
    assert detail['windows']['30']['deferred'] and detail['daily_rate'] is None
    ref=detail['history_reference']
    assert not ref['thirty_days']['complete']
    assert ref['recent_week']['complete'] and ref['previous_week']['complete']
    assert ref['recent_week']['sales']['display']==ref['previous_week']['sales']['display']=='14.00'
    assert ref['change_units']['display']=='0.00' and ref['change_percent']['display']=='0.00%'


def test_ambiguous_recent_day_is_not_complete_just_because_one_copy_is_valid(tmp_path):
    settings, client=setup(tmp_path)
    groups=mixed_inputs()
    row=next(r for r in groups['sales'] if r['sku']=='0001' and r['sales_date']=='2026-10-15')
    groups['sales'].append({**row,'record_id':'SIM-OVERLAP-RECENT','quantity':'9'})
    ctx=context(['0001','0002'])
    ctx['assumptions']={'0002':factor()}
    path=analyze(client,settings,groups,ctx=ctx)
    ref=client.get(path+'/sku?sku=0001').json()['history_reference']
    assert not ref['recent_week']['complete'] and ref['recent_week']['sales'] is None
    assert ref['previous_week']['complete']
    assert ref['recent_week']['invalid_records']==['SIM-OVERLAP-RECENT']
