# AC01–AC16 本地验收对照

此表固定检查目标和公开入口，执行结果／候选完整 SHA／环境／逐次实测见 [09 记录](acceptance-09.md)。不把本表或既往通过记录独立称为本次运行结果。原始 PRD、规则和真实验收门不改写。

| AC | 独立预期和本地检查 | 自动证据入口 | 外部限制 |
| --- | --- | --- | --- |
| 01 | 同业务 CSV／XLSX 保留来源、版本和相同规范／结果指纹 | test_imports:test_equivalent_templates_preserve_text_zero_and_source_pending；test_analysis:test_full_scope_results_and_fingerprint_match_between_csv_and_xlsx；冻结手算双格式与固定测量 | 不证明真实报表映射 |
| 02 | 好 SKU 正常，缺关键项暂缓并有原文件／行／字段定位；全暂缓仍完整 | test_imports:test_sku_failures_zero_unknown_and_legal_batch_splits_remain_separate；test_analysis:test_unknown_cost_conflicted_inventory_and_all_deferred_are_complete_business_results | 不用模拟补真实缺失 |
| 03 | 费用未知与明确零分开；库存冲突不合并掩盖 | 同上；test_imports:test_conflicting_starting_evidence_at_the_same_instant_is_deferred | 真实税费／净额未验证 |
| 04 | A 7天利润153.30／30天657.00；B供货10利润109.50，仍有排名与限制 | manifest hand_expected；test_local_acceptance:test_frozen_prd_literals_survive_each_actual_import_format | 构造成本不代表平台报价 |
| 05 | C第10天仅30天卖42；E–H销量2/48、0/46、0/2、0/0 | 冻结 boundaries-v2；test_local_acceptance:test_frozen_day_and_intraday_boundaries_survive_each_import_format | 没有供应不默认费用零 |
| 06 | 未知可售日不计供给，已知现货仍算；改评估日重检起点 | test_analysis:test_unknown_future_date_keeps_known_stock_and_new_date_cannot_reuse_old_context；联合 HTTP | 真实日期依据待来源验证 |
| 07 | 原仓不当FBA现货，跨市场k须显式；k=0.5依然待验证 | test_new_listings:test_new_listing_uses_explicit_factor_and_has_its_own_rank_in_the_same_analysis；联合双格式输入 | 不证明换算系数准确 |
| 08 | 完整周、前周零、缺一天分别处理；不改30日基线 | test_new_listings:test_rolling_week_reference_does_not_replace_the_thirty_day_baseline；test_previous_zero_and_missing_days_remain_distinct | 不证明预测精度 |
| 09 | 两类型×两窗口各自排序、行动、供货限制、七项费用 | test_new_listings；new-listings.spec.ts；local-acceptance.spec.mjs | 不将两窗口相加 |
| 10 | 同固定条件／业务输入可重算，精确舍入和稳定并列；101统一排名 | test_analysis:test_same_business_inputs_recompute_identically_and_obey_daily_conservation；test_ties_use_exact_ratios_then_exact_sales_then_unicode_sku；冻结101测试；手算A/I/J | 备份恢复另在12 |
| 11 | 普通选品／主管按职责，真实两会话竞争；所有者仅测试自审，记录本人 | test_decisions:test_test_owner_can_self_review_only_in_test_and_simulation_never_becomes_formal；test_withdraw_and_decide_race_has_exactly_one_terminal_event；test_conflict_and_decision_race_uses_latest_state_after_write_lock | 测试自审不称独立复核 |
| 12 | 新版本／情景不覆盖父结果和旧决定；后来冲突重新门控 | test_scenarios；test_decisions:test_withdraw_reconsider_and_later_conflict_preserve_frozen_history；联合 HTTP | 正式原件与恢复仍待相应条件 |
| 13 | 替身超时／不可用时业务仍完成；手动只重试AI，父／子上下文分开 | test_ai；test_local_acceptance:test_delay_and_separate_conversations_remain_usable_while_ai_is_unconfigured；联合浏览器 | **仅本地替身部分；实际模型10未验证** |
| 14 | 默认中文、可切英文、标题原文／缺失SKU回退；旧问答原文，新回答当前语言，不新增分析 | session.spec.ts；ai.spec.ts；local-acceptance.spec.mjs 检查业务写请求数不变 | 不证明真实模型翻译质量 |
| 15 | 100 SKU／9000销量／1000供应；两格式各3次、冷启动、两人并发、结果完整／资源 | tools/local_acceptance.py；Windows原生进程树采样；冻结batch101只验功能 | **仅本地部分；目标机12未验证** |
| 16 | 声明business或格式过关仍pending，正式提交被阻；模拟结果不晋升正式 | test_decisions:test_formal_gate_requires_review_even_for_business_declarations；test_test_owner_can_self_review_only_in_test_and_simulation_never_becomes_formal | 使用构造声明演练，RD仍未验证 |

实际进程／整次重试证据另由 test_queue.py 的接收、校验、计算终止和独占恢复案例，以及 test_ai.py 实际进程终止案例覆盖。部分结果 API 返回 409，失败重试保持原版本／情景，从头计算，历史决定不丢失。

RD01–RD04：待获准真实样本逐来源、卖家／市场／期间、字段与 SKU 映射、税费、原币／汇率口径验证。RD05：待足量起点前历史及独立评价设计，未设定或实现准确率证明。10／11／12／13 保持各自独立任务，不以本地模拟结论代替。
