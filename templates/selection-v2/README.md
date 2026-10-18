# 模拟时间戳扩展模板

所有记录均为 SIMULATED／simulated。五组合同继承 v1，只在库存与供应最后新增 available_at 列。界面选“包含日内时刻”后上传，或 API 明确 contract_version=selection-input-v2。

`blank/` 是五表 XLSX 和五组 CSV 空模板；根目录为表达同一模拟业务的两种格式。例子的评估日起点为 2026-10-16、Australia/Sydney；100 件在途货在 2026-10-22 中午才可售，向后对齐到 2026-10-23，未来 7 天无供应。

随 CSV 包提供 v1 完整 field-contract.md 与 timestamp-extension.md。静态可分析并不保证任意 D 下可算，来源仍待人工核验。本模板不验证任何真实经营记录或目标机性能。
