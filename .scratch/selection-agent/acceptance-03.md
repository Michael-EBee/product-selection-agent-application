# 任务 03 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：已批准方案／计划 `096d8810302da878ec379fab74a58ff16dc7ba07`；用户在 02 完成后要求“继续”，承接 03 本地模拟实现、验证、只读预检及提交。
- 固定实现候选：`ef79efdcabf87a070438efe38358c43b838a3949`；干净起点 `fe87b099daf8acce2f3139120aaee840a45b0fdb`，认领提交 `a5398b0b9ce9fe1f05b325a138e1d7790274891c`。
- 结论：本卡已有商品分析本地实现通过。此为实现者验证及两轴只读预检，不是项目独立验收、完整 PRD、真实来源、预测效果或目标机验收。
- 规则：[existing-product-v1](../../docs/existing-product-analysis.md)；输入：[v1](../../docs/import-contract-v1.md)／[v2](../../docs/import-contract-v2.md)；预检：[preflight-03.md](preflight-03.md)；启动：[README](../../README.md)。

## 固定对象与环境

Windows PowerShell；Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。没有新增或更换依赖，沿用任务 01／02 已审查的 Python 哈希锁及前端完整性锁。分析规则 existing-product-v1；新上下文检查 input-context-v2，旧报告保持原版本。v2 仅添加可选 available_at，不改变 v1 字段或既有数据。

| 文件 | 候选 Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `8c06ec1977e5849354a04d652223a81c708e4374` |
| frontend/src/api-schema.d.ts | `57c3056a4371b14bb7cb75009109dd36a73e3739` |
| docs/import-contract-v1.md | `9a54070998f2f01243e41bb3575d0075433b6fbe` |
| docs/import-contract-v2.md | `af345103ff330a3c77d65827cc28f5a62ac0bbc8` |
| templates/selection-v2/simulated.xlsx | `11b0a635e9b0280ce0fc26ac29de16f4d82d756b` |

v2 XLSX 模拟原件 SHA-256：`d8d66a7fb5920f5e0bf8de0aa43e7ef33282944fa2e2fe0722acc156fb1db477`。两格式原件哈希不要求相同，业务等价按规范值及分析指纹判断。

## 全新目录验证

git archive 固定候选，Expand-Archive 解压到原先不存在的 `runtime/clean03-ef79efd`。重新创建 .venv 和 node_modules，未复制开发环境、dist 或数据库。Python 按哈希锁安装，缓存 wheel 仍受哈希校验；前端离线复用 task02 下载缓存，浏览器复用项目 runtime/ms-playwright。

| 检查 | 实际结果 |
| --- | --- |
| pip install --require-hashes --only-binary=:all: --index-url https://pypi.org/simple -r requirements.lock | 成功；全新项目虚拟环境 |
| npm ci --offline --ignore-scripts --no-audit --cache <项目内 task02 缓存> | 成功，129 包；未运行安装脚本或进行新的漏洞审计 |
| python -m pytest -s | **57 passed**，91.06 秒；原 43 项＋新增 14 项 |
| python -m selection_agent.cli export-openapi --check／pip check | 通过；No broken requirements found |
| npm run api:check／typecheck／build | 全部通过，JS 1,079.26kB／gzip 344.75kB |
| npm run test:e2e | **5 passed**，23.7 秒；独立模拟数据库、真实 Web／worker 及 Chromium |
| migrate → seed-demo → migrate | 全部通过，迁移到 0003，可重复执行 |
| 0002 模拟库升级 | 用 task02 固定归档代码建旧库，再用本候选迁移：1 账号、1 会话、1 版本、41 规范记录、5 原件、1 报告数量保持，规范指纹及原件 SHA-256 不变；旧版本仍算出销量 58／利润 492.00 |

保留 TestClient 弃用提示、NO_COLOR 提示及 Vite 单包告警。pytest-socket 阻止测试网地址连接的提示是预期保护行为；浏览器仅放行回环 8011。两格式完整负载与浏览器并行运行，耗时仅为本机观测。

## 规则与业务证据

PRD 16.6 直接使用文档手算字面量作期望，不从实现反算测试答案。下列为销量／仓储 AUD／利润 AUD，实际两个窗口均逐项通过：

| SKU | 7 天 | 30 天 |
| --- | --- | --- |
| A | 14／0.70／153.30 | 60／3.00／657.00 |
| B | 10／0.50／109.50 | 10／0.50／109.50 |
| C | 0／0／0，暂缓 | 42／2.10／459.90 |
| D | 0／0.30／-0.30，暂缓 | 42／2.60／459.40 |
| I | 0／0.70／-0.70，可排序 | 0／3.00／-3.00，可排序 |
| J | 2／0.40／21.60 | 2／0.40／21.60 |

- 日期边界：E（第 7 日）两窗销量 2／48；F（第 8 日）0／46；G（第 30 日）0／2；H（第 31 日）0／0。日内时刻按业务时区向后对齐，恰好午夜保留当日；v2 CSV／XLSX 结果指纹相同。
- 精度：Fraction 中间值，正负半分远离零，逐项到分后相减。显示同为 0.01% 的不同精确比例仍正确排序，再比较精确销量与 Unicode SKU。另存未舍入利润，不替换展示利润。
- 守恒：每天期初＋供应＝销量＋期末，未满足量不追补；两窗共用轨迹，销量＋期末＝窗口可供量，7 天销量不大于 30 天。
- 未知及暂缓：未知成本保留已知销量、利润未知；库存冲突暂缓；全暂缓仍完整发布且无正常名次。未知未来日期不排除现货；无供应＋历史缺日仍保留零销量和可算 −7／−30 仓储利润，需求未知且保持暂缓。
- 条件绑定：同版本换 D 后重新报告历史／起点／费用问题，旧结果不变；费用问题不掩盖其他独立问题。相同业务输入重新执行、SKU 顺序变化，完整结果与指纹仍相同。
- 性质及证据：按实际参与窗口的有效字段性质传播模拟标记，覆盖费用与供应；保留单位参数、轨迹、供应业务日、来源及原文件／工作表／行。来源始终待核验。
- 持久任务：HTTP 202，独立 worker 计算，完成前结果 409，全范围一次事务发布；固定版本／D／时区／SKU／假设／规则。同幂等命令返回同任务，不同命令 409；匿名、主管发起、跨用途及跨版本拒绝。
- React：发起、终态、7／30 切换、费用／分数展开、轨迹、来源、中英文及重载历史通过；前端不计算业务数值或重排。

开发时浏览器回归曾因两个定位器失败：重载后过早选中版本按钮；使用英文展开按钮名而界面为中文。已按加载状态和可访问名称修正；最终全套通过，未跳过测试。

## 固定负载与限制

两格式均为 100 SKU、9,000 条销量（每 SKU 90 天）、1,000 条库存（含 900 条明确零的附加覆盖记录）、800 条费用、1 来源。完整 100 SKU 发布并逐页读完，30 天均销量 60／利润 510.00，名次 1–100，无截断。业务指纹均为 `7da23a3cead2be8602cb6d7d356de525f667cc2c4bf9ce710459cc1163a3ef2b`。

固定候选全套中，CSV／XLSX 分析提交至全量读取约 2.891／2.355 秒，含独立 worker 启动，但不含已完成的导入；导入校验至版本可见约 1.642／7.103 秒。这不是上传至推荐总耗时，也不是 PRD 30 秒、两用户、内存或目标机达标证据。

全套重建的本机截图：[已有商品详情](../../runtime/clean03-ef79efd/runtime/screenshots/task03-analysis.png)。Python 输出在忽略的 runtime/clean03-ef79efd/runtime-python-checks.txt；升级用模拟旧库在 runtime/clean02-ccffa4b/runtime/task03-upgrade-source，不含真实业务资料。

本卡覆盖 AC02–AC06、AC09、AC10 的已有商品部分；新上架、核验／决定、完整队列恢复、延期及模型仍在后续卡。未验证真实 Amazon／ERP、税费汇率映射、真实预测、实际 glm-4.7-flash、Ubuntu／补丁、阿里云上海 2 核 2GB、HTTPS、资源／OOM／并发及完整备份恢复；没有服务器操作或真实数据外发，最终交付目标保留。

最终证据提交只更新本记录、任务及计划，应用、依赖及测试仍对应固定候选。
