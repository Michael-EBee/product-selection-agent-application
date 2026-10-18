# selection-input-v1 字段合同

业务依据：已批准 PRD 第 15、16、17.5 节；技术实现常量位于 `selection_agent/import_contract.py`。变更字段标识、顺序或含义须另定合同版本，不能让旧版本绑定新含义。本合同只适配固定模板，真实来源／税费映射仍待任务 11。

## 共同格式和定位

五组表头均必须完整且按空模板顺序；所有输入为文本，空值规范为 null，数值仍保存十进制字符串，不经浮点。日期严格 `YYYY-MM-DD`，时间戳 ISO 8601 且带偏移，时区为 IANA 名称。数量为非负整数件，金额／费率为有限十进制，禁止 NaN、Infinity、科学计数法、货币符号及千分位。字符串原文不 trim、不翻译、不改大小写。

每行存服务器生成的版本、组、顺序、原文件、表名与行号；字段标识对应列。`record_id` 在整个版本唯一，来源编号只能指向本版本。转换结果与输入字段一起留存，不用旧版本补齐缺值。原件另存 SHA-256、声明大小、实际保存字节和完整接收标记；指纹只证明完整性，不能证明真实性。

| 共同字段 | 条件／含义 |
| --- | --- |
| record_id | 必填，版本内唯一的文本记录标识 |
| source_id | 必填，指向本版来源行；来源行自身定义这个编号 |
| nature | 必填：simulated（模拟）、actual（已发生事实）、plan（估算／计划）；系统预测不得导入历史事实 |
| field_natures | 可空；JSON 对象，键为本组字段，值为上述三种性质。未覆盖字段继承 nature。预计到仓／可售日期须 plan 或 simulated |
| original_ref | 必填，来源原始文件／原记录定位；原件模板行号另由系统留存 |
| conversion_basis | 必填，原字段、单位及转换方法，直接对应也说明 |
| missing_reason | 缺失原因说明；不能把未知变成零，关键缺失仍产生问题 |

## 商品 products／商品

| 字段 | 条件／含义 |
| --- | --- |
| sku | 必填，库存变体的稳定文本标识，保留 0001 这样的前导零 |
| title | 原文标题，可空并提示；显示时可用 SKU，绝不外部搜索补造 |
| title_basis | 同 SKU 已提供标题存在差异时的说明 |
| target_market | 必填，当前固定 Amazon_AU |
| listing_status | 必填，listed／new；未知保持空并暂缓 |
| source_product_id | 必填，完整来源范围内的商品标识 |
| mapping_basis | 必填，原商品到库存变体的映射依据 |

映射键为来源 system＋seller＋market＋channel＋source_product_id；不按标题、孤立 ASIN 或来源编号合并。同一键映射不同 SKU 时相关双方暂缓。同 SKU 多行仍是一个 SKU，目标属性须一致。

## 日销量 sales／日销量

| 字段 | 条件／含义 |
| --- | --- |
| sku、source_product_id | 必填，须符合商品完整范围映射 |
| sales_date、timezone | 必填，来源业务日期／时区，须符合来源声明的期间与时区 |
| quantity、unit、metric | 必填，非负整数发货件数；unit=piece，metric=shipped。负数／净销量不能截零冒充发货 |
| selection | 必填，use（参与所选历史）或 reference（只保留参考，不累加） |
| partition、disjoint_basis | 同 SKU／卖家／市场／渠道／日期／时区的 use 行重复时，须有不同互斥明细分区和两侧依据，否则暂缓；跨报表系统也不自动相加 |

缺日期不补零。30 个完整来源业务日、上市状态所需来源、期间完整性仅在指定 D 和时区后判定，静态检查不承诺任意 D 都覆盖。同范围的互不重叠分段报表可以合并覆盖完整 30 日，不要求每份报表单独覆盖全部日期；每行必须属于自己的来源期间。

## 库存与供应 inventory／库存与供应

| 字段 | 条件／含义 |
| --- | --- |
| sku、record_type、location、quantity | 必填；record_type=stock／plan；location=origin／transit／fba；quantity 为实际货量或所引用计划量（整数件） |
| snapshot_at、sellable_quantity | stock 必填；带时区快照、当前可售件数；非 FBA 可售量为 0，FBA 可售量不得超过总量 |
| goods_scope、coverage_refs | stock 必填；企业货量的共享命名范围及分号分隔的不重叠子货量标识。重复覆盖按同一实际时刻检查，时区偏移不同也不能重复 |
| batch_id | 可空的采购／发运批次参考，不能单独作为去重键。合法分批必须使用互不重叠的子货量标识 |
| stock_ref | plan 必填，指向同 SKU／位置的一条 stock；每个关联库存的计划合计不得超过总量减当前可售量；同物理子货量不能经多个快照再次分配 |
| arrival_date、available_date | 可空的计划日期；可售不早于到仓。未知可售日期只提示并排除该部分未来供应，不猜日期、不阻止有依据的现货 |
| plan_basis | plan 必填，计划分配和日期的依据 |
| adjustment_at、adjustment_quantity、adjustment_basis | 可空，三者一起提供；调整对应时点、调整后起点可售件数及可复核依据。调整可售量不得超过实际 quantity，非 FBA 为 0；具体评估按调整后的可售量重新检查剩余分配。不支持用此字段暗改实际总货量，总货量变化须有对应起点的新 stock 记录及依据 |

计划行不增加当前库存；前后快照不累计。静态报告不选定某个 D，起点检查针对具体 D 重新选择恰好对应时点的记录；不能把当日下午快照冒充凌晨库存。

## 成本 costs／成本

| 字段 | 条件／含义 |
| --- | --- |
| sku、item | 必填；item 为 p（单位收入）、c_buy、c_inbound、c_commission、c_fba、c_ad、c_return、w（仓储），对应 PRD 16.4 |
| original_value、currency、original_unit | 原币数额或比例、币种、原计费单位；currency／original_unit 必填；单位为 per_unit／sales_rate／per_day。空值保持未知并暂缓，零值仍需依据 |
| aud_amount | 归一 AUD 的单位金额；w 为每日 AUD 总额，其余为每预计售出件的 AUD 金额。未知不补零 |
| fx_rate、fx_source、fx_date | 非 AUD 必填，显式的 AUD／原币汇率及来源／日期，不提供模拟替代。复杂比例／税费净额转换由 conversion_basis、basis 留证，真实映射另验 |
| valid_from、valid_to | 适用起止日，含两端；未知静态提示，具体窗口不足时暂缓。反向日期为错误 |
| warehouse_scope | w 必填，明确仓储货量／地点的费用范围。不同范围的费用必须说明互不重叠；缺行不视作免费 |
| basis、tax_basis | 必填，估算／明确零费用依据，税／折扣口径。退款损失不得在收入及退货费用重复扣减 |
| net_basis | 出现负数冲减时必填，净额映射与防重复扣减依据；真实冲减仍须来源核验 |

同 SKU／费用项目／仓储范围的费用日期不可重叠。具体评估须每个窗口有一组固定单位参数，仓储范围按每天完整覆盖，未知不产生零利润。数据性质不因被选作未来参数而改为实际经营收益。

## 来源 sources／来源

| 字段 | 条件／含义 |
| --- | --- |
| system、report、provider | 必填，来源系统、报表或记录集合名称及提供者 |
| seller、market、channel | 必填，完整卖家／市场／渠道范围；不适用用 NA:原因 并填 scope_note，不能仅留空或猜测 |
| timezone | 必填，来源 IANA 业务时区 |
| period_start、period_end、snapshot_at | 至少提供完整期间或带偏移快照；不同数据可同一来源内混合，但性质按字段保留 |
| exported_at | 必填，带时区导出／记录提供时间 |
| declaration | 必填，simulated／business／estimate，仅为声明，不改变核验状态 |
| attachment_name | 可空，若有私有附件，用同次上传的精确文件名引用；没有附件仍须 original_ref。缺原证据不伪装核验通过 |
| mapping_version、field_mapping | 必填，本次映射版本与原字段／单位／转换说明 |
| scope_note | 范围不适用、限制或缺口说明 |
| completeness | 必填，complete／partial／unknown；声明 complete 不替代按 D 检查 30 日逐日覆盖 |

系统分别存格式／关联问题、静态报告及具体条件报告。所有来源初始 pending（待核验）；本任务没有核验写接口。更改来源声明或使用新版本不继承已复核结论；模拟始终模拟。

## 上传、解析与故障界限

先创建版本和文件清单，再逐文件 PUT 原始二进制，最后 complete 进入持久队列。单次总额（模板＋附件）最多 10,000,000 字节。清单总额超过上限在接收前拒绝；流式接收每块再核对声明大小和磁盘余量。版本只接受一次完整原件，文件名不用作存储路径，不支持增量合并。

每文件先写该版本 UUID 私有目录内的 `.part` 暂存，完整接收并 fsync 后原子改名为该附件 UUID，才提交 complete 标记；数据库不引用公开静态路径。失败／崩溃暂存保留实际保存范围及部分指纹，下载明确 incomplete；不冒充完整原件。Web 单实例重启将未完成接收标为 interrupted，worker 重启将进行中校验标为 failed，队列保留。已有历史不自动清理。

防护阈值：最多 20 个文件；每组 50,000 数据行；每字段最多 4,000 字符；XLSX 最多 200 ZIP 成员、解压总量 80,000,000 字节、单成员 40,000,000 字节、压缩比 250；最大列为合同现有最长表头，行坐标最多 50,001。先安全扫描 XML 拒绝 DTD、实体、公式、外链和宏，再 openpyxl read_only 按行读取。CSV 按 UTF-8 流式读取；阈值超限整体失败，不静默裁剪。私有来源附件只按字节保存，不解析内容。

默认保留至少 50,000,000 字节磁盘余量，接收前还要求本次声明总额可用；每块写入再查余量。空间不足拒绝新写，历史可读。此为本地保守阈值，目标机磁盘预算与同时操作仍须任务 12 实测。

## 问题码及结论

四个层级独立：file（版本不可分析且不发布规范记录）、sku（准确定位 SKU 暂缓，其他可继续）、warning（非关键提示）、source（来源待核验）。字段错误在影响范围明确时跟随所引用 SKU；无法定位的坏行升级 file。报告保留原文件／工作表／行及字段名。

- 文件结构／解析：HEADER、GROUPS、EMPTY_IDENTITY_GROUP、ROW_WIDTH、ROW_LIMIT、TEXT_LIMIT、TEXT_CELLS_REQUIRED、CSV_PARSE、XLSX_PARSE、ZIP_LIMIT、DIMENSION_LIMIT、ACTIVE_CONTENT、INTEGRITY、RECORD_DUPLICATE、SOURCE_DUPLICATE、SKU_REFERENCE。
- 字段／来源：REQUIRED、VALUE、FIELD_NATURE、PLAN_NATURE、FACT_NATURE、SOURCE_REFERENCE、SOURCE_SCOPE、SOURCE_COVERAGE、ATTACHMENT_REFERENCE、SOURCE_PENDING。
- 映射／销量：MAPPING_CONFLICT、TARGET_CONFLICT、TITLE_CONFLICT、TITLE_MISSING、SALES_MAPPING、SALES_COVERAGE、SALES_OVERLAP。
- 库存／供应：STOCK_REQUIRED、SELLABLE_QUANTITY、STOCK_OVERLAP、ADJUSTMENT_REQUIRED、ADJUSTMENT_QUANTITY、ADJUSTMENT_CONFLICT、PLAN_REFERENCE、PLAN_ALLOCATION、PLAN_SNAPSHOT_AMBIGUOUS、PLAN_BASIS、AVAILABLE_UNKNOWN、DATE_ORDER。
- 费用：COST_UNKNOWN、NET_BASIS、FX_REQUIRED、COST_PERIOD_UNKNOWN、WAREHOUSE_SCOPE、COST_UNIT、COST_OVERLAP。
- 具体评估条件：HISTORY_SOURCE、HISTORY_SCOPE、HISTORY_INCOMPLETE、DEMAND_FACTOR、STARTING_STOCK、STARTING_STOCK_CONFLICT、PLAN_STARTING_STOCK、PLAN_ALLOCATION_CONTEXT、COST_WINDOW、STORAGE_WINDOW。
- 操作／状态：upload_too_large、upload_state、upload_incomplete、receive_interrupted、storage_full、version_not_ready、file_not_available、action_forbidden、duplicate_filename。接收失败原因另存 RECEIVE_INTERRUPTED／UPLOAD_SIZE／STORAGE_FULL；校验失败另存 VALIDATION_FAILED／VALIDATION_INTERRUPTED。

`ready` 只代表静态可分析，不代表全部 SKU 可算。`POST .../context-checks` 必须明确 evaluation_date、timezone、skus、逐 SKU history_sources 和 assumptions（new SKU 的 value／basis／nature），绑定合同及检查规则，另存不可变报告；GET 可回看。任务 02 的历史规则为 input-context-v1；任务 03 新检查用 input-context-v2，兼容本字段合同并新增日内时刻边界，旧报告不改写。改变任一条件重新检查，不能将旧报告无条件复用。没有实际调用模型、读取真实业务文件或验证目标服务器。
