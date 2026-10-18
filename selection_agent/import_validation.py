import csv
import hashlib
import json
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from zipfile import ZipFile, BadZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from defusedxml.ElementTree import iterparse
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from xml.etree.ElementTree import ParseError

from .import_contract import (FIELDS, FIELDS_V2, SHEETS, MAX_ROWS, MAX_TEXT, REQUIRED, ENUMS,
                              DATES, TIMESTAMPS, INTEGERS, DECIMALS, NATURES)


class FileProblem(Exception):
    def __init__(self, code, location=None):
        self.code, self.location = code, location or {}


def issue(code, row=None, field='', severity='sku', skus=None):
    return {'code': code, 'severity': severity, 'skus': skus if skus is not None else
            ([row['values']['sku']] if row and row['values'].get('sku') else []),
            'field': field, 'location': row['location'] if row else {}}


def parse_files(files, contract_version='selection-input-v1'):
    """Iterate CSV / XLSX rows, retaining every row up to explicit fail-closed limits."""
    groups = {g: [] for g in FIELDS}
    fields = FIELDS_V2 if contract_version == 'selection-input-v2' else FIELDS
    seen_groups = []

    def consume(group, rows, filename, sheet=''):
        seen_groups.append(group)
        header = next(rows, None)
        if header is None or list(header) != fields[group]:
            raise FileProblem('HEADER', {'file': filename, 'sheet': sheet, 'row': 1})
        for number, cells in enumerate(rows, 2):
            loc = {'file': filename, 'sheet': sheet, 'row': number}
            if number > MAX_ROWS + 1:
                raise FileProblem('ROW_LIMIT', loc)
            cells = list(cells)
            if sheet and len(cells) < len(header):
                cells += [None] * (len(header) - len(cells))
            if len(cells) != len(header):
                raise FileProblem('ROW_WIDTH', loc)
            if any(v is not None and not isinstance(v, str) for v in cells):
                raise FileProblem('TEXT_CELLS_REQUIRED', loc)
            if any(len(v or '') > MAX_TEXT or '\x00' in (v or '') for v in cells):
                raise FileProblem('TEXT_LIMIT', loc)
            groups[group].append({'values': dict(zip(header, [v if v not in ('', None) else None for v in cells])),
                                  'location': loc})

    for f in files:
        if f['kind'] == 'attachment':
            continue
        if f['kind'] != 'workbook':
            try:
                with f['path'].open('r', encoding='utf-8-sig', newline='') as stream:
                    csv.field_size_limit(MAX_TEXT)
                    consume(f['kind'], iter(csv.reader(stream, strict=True)), f['name'])
            except (UnicodeError, csv.Error):
                raise FileProblem('CSV_PARSE', {'file': f['name']}) from None
            continue
        # Inspect the compressed package before openpyxl allocates styles/shared strings.
        try:
            with ZipFile(f['path']) as archive:
                members = archive.infolist()
                names = [m.filename for m in members]
                if (len(members) > 200 or len(set(names)) != len(names) or
                        sum(m.file_size for m in members) > 80_000_000 or
                        any(m.file_size > 40_000_000 or m.flag_bits & 1 or
                            m.file_size > max(1, m.compress_size) * 250 for m in members)):
                    raise FileProblem('ZIP_LIMIT')
                if any('vbaproject' in n.lower() or 'externallinks' in n.lower() for n in names):
                    raise FileProblem('ACTIVE_CONTENT')
                for member in members:
                    if not member.filename.endswith(('.xml', '.rels')):
                        continue
                    with archive.open(member) as stream:
                        for _, element in iterparse(stream, events=('end',), forbid_dtd=True):
                            if (element.tag.rsplit('}', 1)[-1] == 'f' or
                                    element.attrib.get('TargetMode') == 'External'):
                                raise FileProblem('ACTIVE_CONTENT')
                            # Bound sparse worksheet dimensions even when Excel's dimension metadata lies.
                            if element.tag.rsplit('}', 1)[-1] == 'c':
                                match = re.fullmatch(r'([A-Z]+)([0-9]+)', element.attrib.get('r', ''))
                                column = 0
                                if match:
                                    for character in match[1]:
                                        column = column * 26 + ord(character) - ord('A') + 1
                                    if column > max(map(len, fields.values())) or int(match[2]) > MAX_ROWS + 1:
                                        raise FileProblem('DIMENSION_LIMIT')
                            element.clear()
            with f['path'].open('rb') as original:
                workbook = load_workbook(original, read_only=True, data_only=False, keep_links=False)
                try:
                    if set(workbook.sheetnames) != set(SHEETS.values()) or len(workbook.sheetnames) != 5:
                        raise FileProblem('GROUPS')
                    for group, sheet in SHEETS.items():
                        ws = workbook[sheet]
                        ws.reset_dimensions()
                        consume(group, iter(ws.iter_rows(values_only=True)), f['name'], sheet)
                finally:
                    workbook.close()
        except FileProblem:
            raise
        except (BadZipFile, KeyError, ValueError, TypeError, OSError, ParseError, DefusedXmlException):
            raise FileProblem('XLSX_PARSE', {'file': f['name']}) from None
    if sorted(seen_groups) != sorted(FIELDS):
        raise FileProblem('GROUPS')
    if any(not groups[g] for g in ('products', 'sources')):
        raise FileProblem('EMPTY_IDENTITY_GROUP')
    return groups


def static_report(groups, attachment_names):
    problems = []
    products = {r['values']['sku'] for r in groups['products'] if r['values'].get('sku')}
    all_ids = set()
    sources = {}
    for row in groups['sources']:
        sid = row['values']['source_id']
        if sid in sources:
            problems.append(issue('SOURCE_DUPLICATE', row, 'source_id', 'file'))
        sources[sid] = row['values']

    def add(code, row, field='', severity='sku', skus=None):
        if severity == 'sku' and not row['values'].get('sku'):
            sid = row['values'].get('source_id')
            affected = {r['values'].get('sku') for g, rows in groups.items() if g != 'sources'
                        for r in rows if r['values'].get('source_id') == sid}
            if sid and affected and None not in affected and affected <= products:
                skus = sorted(affected)
            else:
                severity = 'file'
        problems.append(issue(code, row, field, severity, skus))

    for group, rows in groups.items():
        for row in rows:
            v = row['values']
            for field in ['record_id', 'source_id', 'nature', 'original_ref', 'conversion_basis'] + REQUIRED[group]:
                if not v[field] or not v[field].strip():
                    add('REQUIRED', row, field)
            if v['record_id'] in all_ids:
                add('RECORD_DUPLICATE', row, 'record_id', 'file')
            all_ids.add(v['record_id'])
            if group != 'sources' and v.get('sku') not in products:
                add('SKU_REFERENCE', row, 'sku', 'file')
            for field, value in v.items():
                if value is None:
                    continue
                try:
                    if field in ENUMS and value not in ENUMS[field]:
                        raise ValueError()
                    if field in DATES and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) or date.fromisoformat(value) is None):
                        raise ValueError()
                    if field in TIMESTAMPS and datetime.fromisoformat(value).utcoffset() is None:
                        raise ValueError()
                    if field in INTEGERS and not re.fullmatch(r'\d+', value):
                        raise ValueError()
                    if field in DECIMALS:
                        if not re.fullmatch(r'-?\d+(\.\d+)?', value) or not Decimal(value).is_finite():
                            raise ValueError()
                    if field == 'timezone':
                        ZoneInfo(value)
                except (ValueError, InvalidOperation, ZoneInfoNotFoundError):
                    add('VALUE', row, field)
            try:
                natures = json.loads(v['field_natures'] or '{}')
                if not isinstance(natures, dict) or any(k not in v or n not in NATURES for k, n in natures.items()):
                    raise ValueError()
                row['field_natures'] = {k: natures.get(k, v['nature']) for k in v if v[k] is not None}
                for field in ('arrival_date', 'available_date', 'available_at'):
                    if v.get(field) and row['field_natures'][field] not in {'simulated', 'plan'}:
                        add('PLAN_NATURE', row, field)
                fact_fields = ('quantity', 'sales_date') if group == 'sales' else (
                    ('quantity', 'sellable_quantity', 'snapshot_at', 'adjustment_quantity', 'adjustment_at')
                    if group == 'inventory' and v['record_type'] == 'stock' else ())
                for field in fact_fields:
                    if v.get(field) and row['field_natures'][field] == 'plan':
                        add('FACT_NATURE', row, field)
            except (ValueError, TypeError, AttributeError):
                add('FIELD_NATURE', row, 'field_natures')
            if v['source_id'] not in sources:
                add('SOURCE_REFERENCE', row, 'source_id')
            if group == 'sources':
                for field in ('seller', 'market', 'channel'):
                    if v[field] and v[field].startswith('NA:') and not v['scope_note']:
                        add('SOURCE_SCOPE', row, field)
                if not v['snapshot_at'] and not (v['period_start'] and v['period_end']):
                    add('SOURCE_COVERAGE', row, 'period_start')
                if v['attachment_name'] and v['attachment_name'] not in attachment_names:
                    add('ATTACHMENT_REFERENCE', row, 'attachment_name', 'source')
                problems.append(issue('SOURCE_PENDING', row, severity='source', skus=[]))

    # Only use validated values for relation checks. Typed invalid fields already defer the SKU.
    invalid_locations = {json.dumps(p['location'], sort_keys=True) for p in problems if p['severity'] in {'sku', 'file'}}
    clean = {g: [r for r in rows if json.dumps(r['location'], sort_keys=True) not in invalid_locations] for g, rows in groups.items()}

    def scope(v):
        s = sources.get(v['source_id'], {})
        return tuple(s.get(k) for k in ('system', 'seller', 'market', 'channel'))

    mappings, targets = {}, {}
    for row in clean['products']:
        v = row['values']
        key = (*scope(v), v['source_product_id'])
        if key in mappings and mappings[key] != v['sku']:
            add('MAPPING_CONFLICT', row, 'source_product_id', skus=[mappings[key], v['sku']])
        mappings[key] = v['sku']
        target = (v['target_market'], v['listing_status'])
        if v['sku'] in targets and targets[v['sku']][0] != target:
            add('TARGET_CONFLICT', row, 'listing_status')
        if v['sku'] in targets and targets[v['sku']][1] and v['title'] and targets[v['sku']][1] != v['title'] and not v['title_basis']:
            add('TITLE_CONFLICT', row, 'title')
        targets[v['sku']] = (target, v['title'])
        if not v['title']:
            add('TITLE_MISSING', row, 'title', 'warning')
    sales_seen = defaultdict(list)
    for row in clean['sales']:
        v = row['values']
        if mappings.get((*scope(v), v['source_product_id'])) != v['sku']:
            add('SALES_MAPPING', row, 'source_product_id')
        s = sources.get(v['source_id'], {})
        if (v['timezone'] != s.get('timezone') or not s.get('period_start') or not s.get('period_end') or
                not s['period_start'] <= v['sales_date'] <= s['period_end']):
            add('SALES_COVERAGE', row, 'sales_date')
        if v['selection'] == 'use':
            # Same SKU/day/market/channel across report systems is overlapping until partition evidence exists.
            key = (v['sku'], *scope(v)[1:], v['sales_date'], v['timezone'])
            for previous in sales_seen[key]:
                p = previous['values']
                if not (v['partition'] and p['partition'] and v['partition'] != p['partition'] and v['disjoint_basis'] and p['disjoint_basis']):
                    add('SALES_OVERLAP', row, 'partition')
            sales_seen[key].append(row)

    stocks = {r['values']['record_id']: r for r in clean['inventory'] if r['values']['record_type'] == 'stock'}
    coverage, allocations, plan_parents = {}, defaultdict(int), {}
    for row in clean['inventory']:
        v = row['values']
        qty = int(v['quantity'])
        if v['record_type'] == 'stock':
            if v.get('available_at'):
                add('VALUE', row, 'available_at')
            for field in ('snapshot_at', 'sellable_quantity', 'goods_scope', 'coverage_refs'):
                if not v[field]:
                    add('STOCK_REQUIRED', row, field)
            available = int(v['sellable_quantity'] or 0)
            if available > qty or (v['location'] != 'fba' and available):
                add('SELLABLE_QUANTITY', row, 'sellable_quantity')
            refs = (v['coverage_refs'] or '').split(';')
            if len(set(refs)) != len(refs):
                add('STOCK_OVERLAP', row, 'coverage_refs')
            for ref in refs:
                key = (v['goods_scope'], datetime.fromisoformat(v['snapshot_at']).astimezone(timezone.utc) if v['snapshot_at'] else None, ref)
                if key in coverage:
                    add('STOCK_OVERLAP', row, 'coverage_refs', skus=sorted({v['sku'], coverage[key]}))
                coverage[key] = v['sku']
            adjustments = [v[k] for k in ('adjustment_at', 'adjustment_quantity', 'adjustment_basis')]
            if any(adjustments) and not all(adjustments):
                add('ADJUSTMENT_REQUIRED', row, 'adjustment_basis')
            if v['adjustment_quantity'] is not None and (int(v['adjustment_quantity']) > qty or
                    v['location'] != 'fba' and int(v['adjustment_quantity']) > 0):
                add('ADJUSTMENT_QUANTITY', row, 'adjustment_quantity')
            if (v['snapshot_at'] and v['adjustment_at'] and v['adjustment_quantity'] is not None and
                    datetime.fromisoformat(v['snapshot_at']) == datetime.fromisoformat(v['adjustment_at']) and
                    int(v['adjustment_quantity']) != available):
                add('ADJUSTMENT_CONFLICT', row, 'adjustment_quantity')
        else:
            parent = stocks.get(v['stock_ref'])
            if not parent or parent['values']['sku'] != v['sku'] or parent['values']['location'] != v['location']:
                add('PLAN_REFERENCE', row, 'stock_ref')
            else:
                pv = parent['values']
                for ref in (pv['coverage_refs'] or '').split(';'):
                    identity = (pv['goods_scope'], ref)
                    if identity in plan_parents and plan_parents[identity] != v['stock_ref']:
                        add('PLAN_SNAPSHOT_AMBIGUOUS', row, 'stock_ref')
                    plan_parents[identity] = v['stock_ref']
                allocations[v['stock_ref']] += qty
                if allocations[v['stock_ref']] > int(pv['quantity']) - int(pv['sellable_quantity'] or 0):
                    add('PLAN_ALLOCATION', row, 'quantity')
            if not v['plan_basis']:
                add('PLAN_BASIS', row, 'plan_basis')
            if not v['available_date'] and not v.get('available_at'):
                add('AVAILABLE_UNKNOWN', row, 'available_date', 'warning')
            if v['available_date'] and v['arrival_date'] and v['available_date'] < v['arrival_date']:
                add('DATE_ORDER', row, 'available_date')
    costs_seen = defaultdict(list)
    for row in clean['costs']:
        v = row['values']
        for field in ('original_value', 'aud_amount'):
            if v[field] is None:
                add('COST_UNKNOWN', row, field)
            elif Decimal(v[field]) < 0 and not v['net_basis']:
                add('NET_BASIS', row, field)
        if v['currency'] != 'AUD':
            for field in ('fx_rate', 'fx_source', 'fx_date'):
                if not v[field]:
                    add('FX_REQUIRED', row, field)
            if v['fx_rate'] and Decimal(v['fx_rate']) <= 0:
                add('VALUE', row, 'fx_rate')
        if not v['valid_from'] or not v['valid_to']:
            add('COST_PERIOD_UNKNOWN', row, 'valid_from', 'warning')
        elif v['valid_from'] > v['valid_to']:
            add('DATE_ORDER', row, 'valid_to')
        if v['item'] == 'w' and (not v['warehouse_scope'] or v['original_unit'] != 'per_day'):
            add('WAREHOUSE_SCOPE', row, 'warehouse_scope')
        if v['item'] != 'w' and v['original_unit'] == 'per_day':
            add('COST_UNIT', row, 'original_unit')
        key = (v['sku'], v['item'], v['warehouse_scope'] if v['item'] == 'w' else '')
        for previous in costs_seen[key]:
            if (v['valid_from'] and v['valid_to'] and previous['valid_from'] and previous['valid_to'] and
                    max(v['valid_from'], previous['valid_from']) <= min(v['valid_to'], previous['valid_to'])):
                add('COST_OVERLAP', row, 'valid_from')
        costs_seen[key].append(v)
    return problems


def input_fingerprint(groups):
    payload = {g: [r['values'] for r in rows] for g, rows in groups.items()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
