"""PRD 16 deterministic rules: exact fractions, one daily trajectory, explicit cent rounding."""
import hashlib
import json
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from zoneinfo import ZoneInfo

from .evaluation_inputs import check_context, saleable_business_date

RULE_VERSION = 'recommendations-v2'
UNIT_ITEMS = ('p', 'c_buy', 'c_inbound', 'c_commission', 'c_fba', 'c_ad', 'c_return')


def cents(value):
    n, d = (abs(value) * 100).as_integer_ratio()
    return (-1 if value < 0 else 1) * ((2 * n + d) // (2 * d))


def cent_text(value):
    return ('-' if value < 0 else '') + f'{abs(value) // 100}.{abs(value) % 100:02d}'


def exact(value, percent=False):
    if value is None:
        return None
    value = Fraction(value)
    return {'numerator': str(value.numerator), 'denominator': str(value.denominator),
            'display': cent_text(cents(value * (100 if percent else 1))) + ('%' if percent else '')}


def money(value):
    return None if value is None else exact(value) | {'cents': str(cents(value))}


def simulated(row):
    try:
        overrides = json.loads(row['values']['field_natures'] or '{}')
    except (ValueError, TypeError):
        overrides = {}
    if not isinstance(overrides, dict):
        overrides = {}
    return any(overrides.get(k, row['values']['nature']) == 'simulated'
               for k, v in row['values'].items() if v not in (None, '') and k not in {'nature', 'field_natures'})


def history_reference(history, sources, start, usable, bad_locations):
    local = start.astimezone(ZoneInfo(sources[0]['values']['timezone']))
    end = local.date() - timedelta(days=1)
    invalid = []
    for row in history:
        if json.dumps(row['location'], sort_keys=True) in bad_locations:
            v = row['values']
            try:
                day = date.fromisoformat(v['sales_date']).isoformat()
            except (ValueError, TypeError):
                day = None
            invalid.append((day, v['record_id']))

    def period(first, last):
        dates = {(end - timedelta(days=i)).isoformat() for i in range(first, last + 1)}
        rows = [r['values'] for r in history if r['values']['sales_date'] in dates and
                json.dumps(r['location'], sort_keys=True) not in bad_locations]
        missing = sorted(dates - {r['sales_date'] for r in rows})
        covered = {day for day in dates for s in sources if s['values']['completeness'] == 'complete' and
                   s['values']['period_start'] and s['values']['period_end'] and
                   s['values']['period_start'] <= day <= s['values']['period_end']}
        covered -= {day for day in dates for s in sources if s['values']['completeness'] != 'complete' and
                    s['values']['period_start'] and s['values']['period_end'] and
                    s['values']['period_start'] <= day <= s['values']['period_end']}
        uncovered = sorted(dates - covered)
        invalid_records = sorted(rid for day, rid in invalid if day is None or day in dates)
        complete = usable and not missing and not uncovered and not invalid_records
        observed = sum((Fraction(r['quantity']) for r in rows), Fraction(0)) if usable else None
        return {'start': min(dates), 'end': max(dates), 'complete': bool(complete), 'missing_dates': missing,
                'uncovered_dates': uncovered, 'invalid_records': invalid_records,
                'observed_sales': exact(observed), 'sales': exact(observed) if complete else None}

    recent, previous = period(0, 6), period(7, 13)
    change = None
    percent = None
    reason = 'history_incomplete'
    if recent['complete'] and previous['complete']:
        def quantity(p):
            v = p['sales']
            return Fraction(int(v['numerator']), int(v['denominator']))
        change = quantity(recent) - quantity(previous)
        prior = quantity(previous)
        percent = change / prior if prior else None
        reason = None if prior else 'previous_zero'
    return {'timezone': str(local.tzinfo), 'cutoff': local.isoformat(), 'thirty_days': period(0, 29),
            'recent_week': recent, 'previous_week': previous, 'change_units': exact(change),
            'change_percent': exact(percent, percent=True), 'change_reason': reason,
            'sources': [{k: s['values'][k] for k in ('source_id', 'system', 'seller', 'market', 'channel', 'timezone', 'period_start', 'period_end', 'completeness')}
                        for s in sorted(sources, key=lambda s: s['values']['source_id'])]}


def calculate(groups, context, static_issues, on_batch=None):
    problems = check_context(groups, context, static_issues)
    start = datetime.combine(date.fromisoformat(context['evaluation_date']), time(), ZoneInfo(context['timezone']))
    d = start.date()
    result = []
    ranking_values = {}
    for sku in sorted(context['skus']):
        rows = {g: [r for r in entries if r['values'].get('sku') == sku] for g, entries in groups.items() if g != 'sources'}
        sku_problems = [p for p in problems if sku in p['skus']]
        static = [p for p in static_issues if p['severity'] == 'sku' and sku in p['skus']]
        location_groups = {json.dumps(r['location'], sort_keys=True): g for g, entries in rows.items() for r in entries}
        broken_groups = {location_groups.get(json.dumps(p['location'], sort_keys=True), 'sources') for p in static}
        products = rows['products']
        title = next((r['values']['title'] for r in products if r['values']['title']), sku)
        listing_status = products[0]['values']['listing_status']
        kind = 'new' if listing_status == 'new' else 'listed'
        factor = context['assumptions'].get(sku) if kind == 'new' else None
        ids = context['history_sources'].get(sku, [])
        sources = [r for r in groups['sources'] if r['values']['source_id'] in ids]
        history = []
        reference = None
        r = None
        if sources and not broken_groups & {'products', 'sources'}:
            source = sources[0]['values']
            end = start.astimezone(ZoneInfo(source['timezone'])).date() - timedelta(days=1)
            days = {(end - timedelta(days=i)).isoformat() for i in range(30)}
            selected = [v for v in rows['sales'] if v['values']['source_id'] in ids and v['values']['selection'] == 'use']
            history = [v for v in selected if v['values']['sales_date'] in days]
            scopes = {tuple(s['values'][k] for k in ('seller','market','channel','timezone')) for s in sources}
            usable = (len(scopes) == 1 and set(ids) == {s['values']['source_id'] for s in sources} and
                (kind == 'new' or all(s['values']['market'] == 'Amazon_AU' for s in sources)))
            reference = history_reference(selected, sources, start, usable,
                {json.dumps(p['location'], sort_keys=True) for p in static})
            if not broken_groups & {'sales'} and not any(p['code'].startswith('HISTORY_') for p in sku_problems) and reference['thirty_days']['complete']:
                r = sum(Fraction(v['values']['quantity']) for v in history) / 30
        source_rate = r
        if kind == 'new':
            r = r * Fraction(factor['value']) if r is not None and factor is not None else None
        stock = []
        q0 = None
        supplies = [Fraction(0) for _ in range(30)]
        used_plans = []
        plan_evidence = []
        inventory_errors = any(p['code'].startswith(('STARTING_', 'PLAN_', 'SUPPLY_DATE_')) for p in sku_problems)
        if not broken_groups & {'inventory', 'products', 'sources'} and not inventory_errors:
            stock = [v for v in rows['inventory'] if v['values']['record_type'] == 'stock' and
                     (datetime.fromisoformat(v['values']['snapshot_at']) == start or
                      v['values']['adjustment_at'] and datetime.fromisoformat(v['values']['adjustment_at']) == start)]
            if stock:
                q0 = sum(Fraction(v['values']['sellable_quantity'] if datetime.fromisoformat(v['values']['snapshot_at']) == start
                                  else v['values']['adjustment_quantity']) for v in stock)
                for plan in rows['inventory']:
                    v = plan['values']
                    if v['record_type'] != 'plan':
                        continue
                    when = v.get('available_at') or v['available_date']
                    business_day = saleable_business_date(when, context['timezone'])
                    plan_evidence.append({'record_id': v['record_id'], 'available_day': business_day.isoformat() if business_day else None})
                    if business_day is not None and 0 <= (business_day - d).days < 30:
                        supplies[(business_day - d).days] += Fraction(v['quantity'])
                        used_plans.append((business_day, plan))
        unit = {}
        unit_rows = []
        bad_cost_ids = {json.dumps(p['location'], sort_keys=True) for p in static}
        for item in UNIT_ITEMS:
            candidates = [v for v in rows['costs'] if v['values']['item'] == item and v['values']['aud_amount'] is not None and
                          v['values']['valid_from'] and v['values']['valid_to'] and v['values']['valid_from'] <= d.isoformat() <= v['values']['valid_to']]
            unit[item] = Fraction(candidates[0]['values']['aud_amount']) if len(candidates) == 1 and json.dumps(candidates[0]['location'], sort_keys=True) not in bad_cost_ids else None
            if unit[item] is not None:
                unit_rows.append(candidates[0])
        storage = [v for v in rows['costs'] if v['values']['item'] == 'w']
        warehouses = {v['values']['warehouse_scope'] for v in storage}
        daily_storage = []
        storage_rows = []
        for offset in range(30):
            day = (d + timedelta(days=offset)).isoformat()
            value = Fraction(0) if warehouses else None
            used = []
            for warehouse in sorted(warehouses):
                covering = [v for v in storage if v['values']['warehouse_scope'] == warehouse and v['values']['valid_from'] and
                            v['values']['valid_to'] and v['values']['valid_from'] <= day <= v['values']['valid_to']]
                if (len(covering) != 1 or covering[0]['values']['aud_amount'] is None or
                        json.dumps(covering[0]['location'], sort_keys=True) in bad_cost_ids):
                    value = None
                    break
                try:
                    value += Fraction(covering[0]['values']['aud_amount'])
                    used.append(covering[0])
                except (ValueError, ZeroDivisionError):
                    value = None
                    break
            daily_storage.append(value)
            storage_rows.append(used)
        trajectory = []
        remaining = q0
        sales = []
        for offset in range(30):
            available = remaining + supplies[offset] if remaining is not None else None
            sold = Fraction(0) if available == 0 else min(r, available) if available is not None and r is not None else None
            after = available - sold if sold is not None else None
            trajectory.append({'date': (d + timedelta(days=offset)).isoformat(), 'opening': exact(remaining),
                'supply': exact(supplies[offset]) if q0 is not None else None, 'available': exact(available),
                'demand': exact(r), 'sold': exact(sold), 'unmet': exact(r - sold) if sold is not None and r is not None else None,
                'remaining': exact(after), 'storage': money(daily_storage[offset])})
            sales.append(sold)
            remaining = after
        windows = {}
        for h in (7, 30):
            issues = [p for p in sku_problems if p.get('window') in (None, h)]
            a = q0 + sum(supplies[:h]) if q0 is not None else None
            q = sum(sales[:h]) if all(x is not None for x in sales[:h]) else None
            u = r * h if r is not None else None
            amounts = {item: q * unit[item] if q is not None and unit[item] is not None and
                       not any(p['code'] == 'COST_WINDOW' and p['field'] == item for p in issues) else None for item in UNIT_ITEMS}
            amounts['w'] = sum(daily_storage[:h]) if all(x is not None for x in daily_storage[:h]) else None
            fees = {item: money(amounts[item]) for item in (*UNIT_ITEMS[1:], 'w')}
            revenue = money(amounts['p'])
            profit_cents = int(revenue['cents']) - sum(int(v['cents']) for v in fees.values()) if revenue and all(v is not None for v in fees.values()) else None
            ratio = q / a if q is not None and a else None
            reasons = sorted({p['code'] for p in issues})
            if a == 0:
                reasons.append('NO_SUPPLY')
            risks = ['SOURCE_PENDING']
            if kind == 'new':
                risks.append('NEW_LISTING_UNVERIFIED')
                if any(v['values']['market'] != 'Amazon_AU' for v in sources):
                    risks.append('CROSS_MARKET_UNVERIFIED')
            used = products + history + stock + unit_rows + [v for day in storage_rows[:h] for v in day]
            used += [v for day, v in used_plans if day < d + timedelta(days=h)]
            source_ids = {v['values']['source_id'] for v in used}
            used += [v for v in groups['sources'] if v['values']['source_id'] in source_ids]
            if any(simulated(row) for row in used) or factor is not None and factor['nature'] == 'simulated':
                risks.append('SIMULATED_INPUT')
            if any(p['code'] == 'AVAILABLE_UNKNOWN' and sku in p['skus'] for p in static_issues):
                risks.append('AVAILABLE_UNKNOWN')
            if u is not None and q is not None and u > q:
                risks.append('SUPPLY_LIMITED')
            if profit_cents is not None and profit_cents <= 0:
                risks.append('NON_POSITIVE_PROFIT')
            if any(v is None for v in (q, a, profit_cents)) and not reasons:
                reasons.append('INPUT_INCOMPLETE')
            deferred = bool(reasons)
            profit = money(Fraction(profit_cents, 100)) if profit_cents is not None else None
            windows[str(h)] = {'window': h, 'rank': None, 'deferred': deferred, 'reasons': reasons, 'issues': issues,
                'risks': risks, 'action': 'review_inputs' if deferred else 'review_price_or_cost' if profit_cents <= 0 else 'prepare_listing' if kind == 'new' else 'prioritize_sales',
                'demand': exact(u), 'available': exact(a), 'sold': exact(q), 'unmet': exact(u - q) if u is not None and q is not None else None,
                'remaining': trajectory[h - 1]['remaining'], 'sell_through': exact(ratio, percent=True),
                'revenue': revenue, 'costs': fees, 'profit': profit}
            windows[str(h)]['unrounded_profit'] = exact(amounts['p'] - sum(amounts[k] for k in (*UNIT_ITEMS[1:], 'w'))) if all(v is not None for v in amounts.values()) else None
            if not deferred:
                ranking_values[sku, h] = (profit_cents, ratio, q)
        evidence_rows = products + history + stock + rows['inventory'] + rows['costs'] + [v for v in groups['sources'] if
                         v['values']['source_id'] in {x['values']['source_id'] for entries in rows.values() for x in entries}]
        unique_evidence = {v['values']['record_id']: v for v in evidence_rows}
        result.append({'sku': sku, 'title': title, 'recommendation_type': kind, 'listing_status': listing_status,
                       'demand_basis': {'source_daily_rate': exact(source_rate), 'factor': factor},
                       'history_reference': reference,
                       'inventory_summary': [v['values'] | {'selected_at_start': v in stock}
                           for v in sorted(rows['inventory'], key=lambda v: v['values']['record_id'])],
                       'windows': windows, 'trajectory': trajectory, 'daily_rate': exact(r),
                       'unit_parameters': {k: exact(v) for k, v in unit.items()}, 'supply_dates': plan_evidence,
                       'evidence': list(unique_evidence.values())})
        if on_batch and (len(result)%100==0 or len(result)==len(context['skus'])):
            first=((len(result)-1)//100)*100
            on_batch(result[first:])
    for h in (7, 30):
        for kind in ('listed', 'new'):
            order = sorted((x for x in result if x['recommendation_type'] == kind and (x['sku'], h) in ranking_values),
                           key=lambda x: tuple(-v for v in ranking_values[x['sku'], h]) + (x['sku'],))
            for index, row in enumerate(order, 1):
                row['windows'][str(h)]['rank'] = index
    # Original evidence and scenario reference IDs are provenance, not business inputs.
    business = [{k: v for k, v in row.items() if k not in {'evidence','scenario_assumptions'}} for row in result]
    for row in business:
        # Location belongs to provenance, not the business fingerprint (XLSX and CSV differ).
        row['windows'] = {h: w | {'issues': [{k: v for k, v in p.items() if k != 'location'} for p in w['issues']]} for h, w in row['windows'].items()}
    normalized = {g: sorted((v['values'] for v in rows), key=lambda v: v['record_id']) for g, rows in groups.items()}
    fingerprint = hashlib.sha256(json.dumps({'rule': RULE_VERSION, 'input': normalized, 'context': context, 'results': business},
                                           sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return result, fingerprint, problems
