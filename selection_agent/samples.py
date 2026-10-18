"""Explicitly simulated template fixtures, also used for the fixed import load."""
import csv
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

from .import_contract import FIELDS, SHEETS


def sample_data(skus=1, days=30):
    groups = {g: [] for g in FIELDS}
    start = date(2026, 10, 16) - timedelta(days=days)

    def row(group, rid, **values):
        result = dict.fromkeys(FIELDS[group], '')
        result.update(record_id=rid, source_id='SIM-SOURCE', nature='simulated',
                      original_ref=f'SIMULATED/{rid}', conversion_basis='SIMULATED fixed text mapping v1')
        result.update(values)
        groups[group].append(result)

    row('sources', 'SIM-SOURCE-ROW', system='SIMULATED-ERP', report='SIMULATED business input',
        provider='SIMULATED TEAM', seller='SIM-SELLER', market='Amazon_AU', channel='Amazon',
        timezone='Australia/Sydney', period_start=start.isoformat(), period_end='2026-11-14',
        snapshot_at='2026-10-16T00:00:00+11:00', exported_at='2026-10-16T00:00:00+11:00',
        declaration='simulated', mapping_version='SIM-MAP-v1', field_mapping='All columns use fixed v1 names; all inputs are simulated',
        completeness='complete')
    for index in range(1, skus + 1):
        sku = f'{index:04}'
        row('products', f'P-{sku}', sku=sku, title=f'SIMULATED 商品 {sku}', target_market='Amazon_AU',
            listing_status='listed', source_product_id=f'SIM-{sku}', mapping_basis='SIMULATED variant identity')
        for offset in range(days):
            row('sales', f'S-{sku}-{offset}', sku=sku, source_product_id=f'SIM-{sku}',
                sales_date=(start + timedelta(days=offset)).isoformat(), timezone='Australia/Sydney',
                quantity='0' if offset == 0 else '2', unit='piece', metric='shipped', selection='use')
        row('inventory', f'I-{sku}', sku=sku, record_type='stock', location='fba',
            snapshot_at='2026-10-16T00:00:00+11:00', quantity='100', sellable_quantity='90',
            goods_scope='SIM-WHOLE-TEAM', coverage_refs=f'LOT-{sku}-A', batch_id='SIM-SHARED-BATCH')
        for item, amount in [('p', '20'), ('c_buy', '5'), ('c_inbound', '1'), ('c_commission', '2'),
                             ('c_fba', '2'), ('c_ad', '0'), ('c_return', '1'), ('w', '1')]:
            row('costs', f'C-{sku}-{item}', sku=sku, item=item, original_value=amount, currency='AUD',
                original_unit='per_day' if item == 'w' else 'per_unit', aud_amount=amount,
                valid_from='2026-10-16', valid_to='2026-11-14', warehouse_scope='fba' if item == 'w' else '',
                basis='SIMULATED explicit zero / estimate', tax_basis='SIMULATED tax/discount basis, not verified')
    return groups


def write_csv_files(directory, groups, fields=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for group, columns in (fields or FIELDS).items():
        with (directory / f'{group}.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(groups[group])


def mixed_sample_data():
    """Two simulated recommendation types with an explicit foreign source timezone."""
    groups = sample_data(skus=2)
    other = {**groups['sources'][0], 'record_id': 'SIM-US-ROW', 'source_id': 'SIM-US',
             'market': 'Amazon_US', 'timezone': 'America/New_York', 'period_start': '2026-09-15'}
    groups['sources'].append(other)
    for group in ('products', 'sales'):
        for row in groups[group]:
            if row['sku'] == '0002':
                row['source_id'] = 'SIM-US'
                if group == 'products':
                    row['listing_status'] = 'new'
                else:
                    row.update(quantity='4', timezone='America/New_York',
                        sales_date=(date.fromisoformat(row['sales_date']) - timedelta(days=1)).isoformat())
    stock = groups['inventory'][1]
    stock.update(location='origin', sellable_quantity='0')
    groups['inventory'].append({**stock, 'record_id': 'SIM-NEW-PLAN', 'record_type': 'plan',
        'stock_ref': stock['record_id'], 'quantity': '100', 'available_date': '2026-10-16',
        'plan_basis': 'SIMULATED launch plan'})
    return groups


def write_workbook(path, groups, fields=None):
    workbook = Workbook(write_only=True)
    for group, columns in (fields or FIELDS).items():
        ws = workbook.create_sheet(SHEETS[group])
        ws.append(columns)
        for row in groups[group]:
            ws.append([row.get(f) or None for f in columns])
    workbook.save(path)


def write_samples(directory, skus=1, days=30):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    groups = sample_data(skus, days)
    write_csv_files(directory, groups)
    write_workbook(directory / 'simulated.xlsx', groups)
    templates = directory / 'blank'
    write_csv_files(templates, {g: [] for g in FIELDS})
    write_workbook(templates / 'template.xlsx', {g: [] for g in FIELDS})
