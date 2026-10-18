"""Validation of explicit analysis inputs; this module does not compute recommendations."""
import json
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .import_contract import COST_ITEMS
from .import_validation import issue

INPUT_CONTEXT_VERSION = 'input-context-v2'


def saleable_business_date(value, timezone):
    if not value:
        return None
    if 'T' not in value and ' ' not in value:
        return date.fromisoformat(value)
    local = datetime.fromisoformat(value).astimezone(ZoneInfo(timezone))
    return local.date() + (timedelta(days=1) if local.timetz().replace(tzinfo=None) != time() else timedelta())


def check_context(groups, context, static_issues):
    problems = [p for p in static_issues if p['severity'] == 'sku' and set(p['skus']) & set(context['skus'])]
    location_groups = {json.dumps(r['location'], sort_keys=True): g for g, rows in groups.items() for r in rows}
    start = datetime.combine(date.fromisoformat(context['evaluation_date']), time(), ZoneInfo(context['timezone']))
    d = start.date()
    sources = {r['values']['source_id']: r['values'] for r in groups['sources']}
    products = {r['values']['sku']: r['values'] for r in groups['products']}

    def add(code, sku, field='', window=None):
        p = issue(code, field=field, skus=[sku])
        if window:
            p['window'] = window
        problems.append(p)

    for sku in context['skus']:
        broken = {location_groups.get(json.dumps(p['location'], sort_keys=True), 'sources') for p in problems if sku in p['skus']}
        product = products[sku]
        if not broken & {'sales', 'products', 'sources'}:
            ids = context['history_sources'].get(sku, [])
            if not ids or any(s not in sources for s in ids):
                add('HISTORY_SOURCE', sku, 'history_sources')
            else:
                selected = [sources[s] for s in ids]
                scopes = {tuple(s[k] for k in ('seller', 'market', 'channel', 'timezone')) for s in selected}
                if len(scopes) != 1 or (product['listing_status'] == 'listed' and any(s['market'] != 'Amazon_AU' for s in selected)):
                    add('HISTORY_SCOPE', sku, 'history_sources')
                else:
                    end = start.astimezone(ZoneInfo(selected[0]['timezone'])).date() - timedelta(days=1)
                    required = {(end - timedelta(days=n)).isoformat() for n in range(30)}
                    rows = [r['values'] for r in groups['sales'] if r['values']['sku'] == sku and
                            r['values']['source_id'] in ids and r['values']['selection'] == 'use' and
                            r['values']['sales_date'] in required]
                    dates = {r['sales_date'] for r in rows}
                    if dates != required or any(s['completeness'] != 'complete' or not s['period_start'] or not s['period_end'] for s in selected):
                        add('HISTORY_INCOMPLETE', sku, 'sales_date')
        if product['listing_status'] == 'new':
            factor = context['assumptions'].get(sku)
            if factor is None or not factor.get('basis'):
                add('DEMAND_FACTOR', sku, 'assumptions')
        if not broken & {'inventory', 'products', 'sources'}:
            stocks = [r['values'] for r in groups['inventory'] if r['values']['sku'] == sku and r['values']['record_type'] == 'stock']
            # Every snapshot segment must have one unambiguous representation at D. Historical snapshots aren't added.
            all_segments = { (s['goods_scope'], ref) for s in stocks for ref in (s['coverage_refs'] or '').split(';') }
            at_start = []
            for stock in stocks:
                if datetime.fromisoformat(stock['snapshot_at']) == start:
                    at_start.append(stock)
                elif (stock['adjustment_at'] and stock['adjustment_quantity'] is not None and stock['adjustment_basis'] and
                      datetime.fromisoformat(stock['adjustment_at']) == start):
                    at_start.append(stock)
            covered = set()
            for stock in at_start:
                segments = {(stock['goods_scope'], ref) for ref in stock['coverage_refs'].split(';')}
                if covered & segments:
                    add('STARTING_STOCK_CONFLICT', sku, 'coverage_refs')
                covered |= segments
            if not stocks or covered != all_segments:
                add('STARTING_STOCK', sku, 'snapshot_at')
            selected_stock_ids = {s['record_id'] for s in at_start}
            for row in groups['inventory']:
                v = row['values']
                if v['sku'] == sku and v['record_type'] == 'plan' and v['stock_ref'] not in selected_stock_ids:
                    add('PLAN_STARTING_STOCK', sku, 'stock_ref')
                if v['sku'] == sku and v['record_type'] == 'plan':
                    day = saleable_business_date(v.get('available_at') or v['available_date'], context['timezone'])
                    if v.get('available_at') and v['available_date'] and day.isoformat() != v['available_date']:
                        add('SUPPLY_DATE_CONFLICT', sku, 'available_at')
                    if day is not None and v['arrival_date'] and day < date.fromisoformat(v['arrival_date']):
                        add('PLAN_DATE_ORDER', sku, 'available_at')
                    if day is not None and day < d and int(v['quantity']) > 0:
                        add('PLAN_BEFORE_START', sku, 'available_date')
            for stock in at_start:
                available = int(stock['sellable_quantity']) if datetime.fromisoformat(stock['snapshot_at']) == start else int(stock['adjustment_quantity'])
                planned = sum(int(r['values']['quantity']) for r in groups['inventory'] if
                              r['values']['record_type'] == 'plan' and r['values']['stock_ref'] == stock['record_id'])
                if planned > int(stock['quantity']) - available:
                    add('PLAN_ALLOCATION_CONTEXT', sku, 'quantity')
        for h in (7, 30):
            end = (d + timedelta(days=h - 1)).isoformat()
            costs = [r['values'] for r in groups['costs'] if r['values']['sku'] == sku]
            for item in COST_ITEMS - {'w'}:
                candidates = [c for c in costs if c['item'] == item and c['aud_amount'] is not None and
                              c['valid_from'] and c['valid_to'] and c['valid_from'] <= d.isoformat() and c['valid_to'] >= end]
                if len(candidates) != 1:
                    add('COST_WINDOW', sku, item, h)
            storage = [c for c in costs if c['item'] == 'w']
            warehouse_scopes = {c['warehouse_scope'] for c in storage}
            if not warehouse_scopes:
                add('STORAGE_WINDOW', sku, 'w', h)
            for warehouse in warehouse_scopes:
                for offset in range(h):
                    day = (d + timedelta(days=offset)).isoformat()
                    covering = [c for c in storage if c['warehouse_scope'] == warehouse and c['aud_amount'] is not None and
                                c['valid_from'] and c['valid_to'] and c['valid_from'] <= day <= c['valid_to']]
                    if len(covering) != 1:
                        add('STORAGE_WINDOW', sku, warehouse, h)
                        break
    return problems
