"""Synthetic PRD 16.6 input, with explicit zero-fee intervals, never inferred zeroes."""
from datetime import date, timedelta

from selection_agent.samples import sample_data


def prd_examples():
    groups = sample_data(skus=6)
    names = dict(zip([f'{n:04}' for n in range(1, 7)], ['A', 'B', 'C', 'D', 'I', 'J']))
    for rows in groups.values():
        for row in rows:
            if 'sku' in row:
                row['sku'] = names[row['sku']]
    for row in groups['products']:
        row['title'] = f"SIMULATED PRD 16.6 {row['sku']}"
    j_index = 0
    for row in groups['sales']:
        row['quantity'] = '0' if row['sku'] == 'I' else '2'
        if row['sku'] == 'J':
            row['quantity'] = '1' if j_index < 15 else '0'
            j_index += 1
    for row in groups['inventory']:
        sku = row['sku']
        if sku == 'B':
            row.update(quantity='10', sellable_quantity='10')
        elif sku == 'J':
            row.update(quantity='2', sellable_quantity='2')
        elif sku in {'C', 'D'}:
            row.update(location='transit', quantity='100', sellable_quantity='0')
        else:
            row.update(quantity='100', sellable_quantity='100')
    for stock in list(groups['inventory']):
        if stock['sku'] in {'C', 'D'}:
            plan = {**stock, 'record_id': stock['record_id'] + '-PLAN', 'record_type': 'plan',
                    'stock_ref': stock['record_id'], 'quantity': '100', 'available_date': '2026-10-25',
                    'arrival_date': '2026-10-20' if stock['sku'] == 'D' else '', 'plan_basis': 'SIMULATED PRD 16.6'}
            groups['inventory'].append(plan)
    unit = {'p': '30', 'c_buy': '8', 'c_inbound': '2', 'c_commission': '3', 'c_fba': '4', 'c_ad': '1', 'c_return': '1'}
    new_costs = []
    start = date(2026, 10, 16)
    active_ranges = {'A': (1, 30), 'B': (1, 5), 'C': (10, 30), 'D': (5, 30), 'I': (1, 30), 'J': (1, 4)}
    for row in groups['costs']:
        if row['item'] != 'w':
            row.update(original_value=unit[row['item']], aud_amount=unit[row['item']])
            new_costs.append(row)
        else:
            first, last = active_ranges[row['sku']]
            for left, right, amount in [(1, first - 1, '0'), (first, last, '0.10'), (last + 1, 30, '0')]:
                if left <= right:
                    new_costs.append({**row, 'record_id': row['record_id'] + f'-{left}',
                        'original_value': amount, 'aud_amount': amount, 'basis': 'SIMULATED PRD explicit active / no-fee interval',
                        'valid_from': (start + timedelta(days=left - 1)).isoformat(), 'valid_to': (start + timedelta(days=right - 1)).isoformat()})
    groups['costs'] = new_costs
    return groups
