"""Fixed v1 input contract. All template values are text, never executable cells."""
CONTRACT_VERSION = 'selection-input-v1'
MAX_BYTES = 10_000_000
MAX_ROWS = 50_000  # per group, including rejected rows; exceeds the PRD fixed load
MAX_TEXT = 4000
COMMON = 'record_id source_id nature field_natures original_ref conversion_basis missing_reason'.split()
FIELDS = {
    'products': COMMON + 'sku title title_basis target_market listing_status source_product_id mapping_basis'.split(),
    'sales': COMMON + 'sku source_product_id sales_date timezone quantity unit metric selection partition disjoint_basis'.split(),
    'inventory': COMMON + 'sku record_type location snapshot_at quantity sellable_quantity goods_scope coverage_refs batch_id stock_ref arrival_date available_date plan_basis adjustment_at adjustment_quantity adjustment_basis'.split(),
    'costs': COMMON + 'sku item original_value currency original_unit aud_amount fx_rate fx_source fx_date valid_from valid_to warehouse_scope basis tax_basis net_basis'.split(),
    'sources': COMMON + 'system report provider seller market channel timezone period_start period_end snapshot_at exported_at declaration attachment_name mapping_version field_mapping scope_note completeness'.split(),
}
FIELDS_V2 = FIELDS | {'inventory': FIELDS['inventory'] + ['available_at']}
SHEETS = dict(zip(FIELDS, ['商品', '日销量', '库存与供应', '成本', '来源']))
NATURES = {'simulated', 'actual', 'plan'}
COST_ITEMS = {'p', 'c_buy', 'c_inbound', 'c_commission', 'c_fba', 'c_ad', 'c_return', 'w'}
REQUIRED = {
    'products': 'sku target_market listing_status source_product_id mapping_basis'.split(),
    'sales': 'sku source_product_id sales_date timezone quantity unit metric selection'.split(),
    'inventory': 'sku record_type location quantity'.split(),
    'costs': 'sku item currency original_unit basis tax_basis'.split(),
    'sources': 'system report provider seller market channel timezone exported_at declaration mapping_version field_mapping completeness'.split(),
}
ENUMS = {
    'nature': NATURES, 'target_market': {'Amazon_AU'}, 'listing_status': {'listed', 'new'},
    'unit': {'piece'}, 'metric': {'shipped'}, 'selection': {'use', 'reference'},
    'record_type': {'stock', 'plan'}, 'location': {'origin', 'transit', 'fba'},
    'item': COST_ITEMS, 'original_unit': {'per_unit', 'sales_rate', 'per_day'},
    'declaration': {'simulated', 'business', 'estimate'}, 'completeness': {'complete', 'partial', 'unknown'},
}
DATES = {'sales_date', 'arrival_date', 'available_date', 'valid_from', 'valid_to', 'fx_date', 'period_start', 'period_end'}
TIMESTAMPS = {'snapshot_at', 'exported_at', 'adjustment_at', 'available_at'}
INTEGERS = {'quantity', 'sellable_quantity', 'adjustment_quantity'}
DECIMALS = {'original_value', 'aud_amount', 'fx_rate'}
