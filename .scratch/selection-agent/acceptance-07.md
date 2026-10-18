# 任务 07 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：用户在 06 完成后要求“继续”，承接 07 本地模拟实现、验证、两轴预检和提交。
- 干净起点：`703a00f27741c54e25078986d883a05b638b035c`；认领 `14fd8c8`。
- 固定实现候选：`8e49f32a295dd422413d43db22735e0fc9553201`。
- 结论：任务 07 本地实现与最终固定候选全新目录复现通过；本记录属于实现者验证和两轴只读预检，不是独立验收、完整 PRD、实际模型、真实来源或目标机验收。
- 操作约定：[延期情景与固定历史](../../docs/delay-scenarios.md)；预检：[preflight-07.md](preflight-07.md)。

## 固定对象与全新环境

Windows PowerShell，Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。无新增依赖。规则仍为 recommendations-v2，输入兼容 selection-input-v1／v2、SIM-MAP-v1，迁移新增 0006；不改原版本和计算公式。

| 候选文件 | Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `7b8c5998beb35c32c5fb19f220c6040310f4fa5b` |
| frontend/src/api-schema.d.ts | `fca48aefce6e0a49fa3bc70b087089ee6b62c4f4` |
| migrations/versions/0006_scenarios.py | `8ebf8b49368cf7413139d63a12f03689d7bb77cb` |
| frontend/src/Scenarios.tsx | `f3a375b710c104b2c207be7720c042bbe169055d` |

git archive 固定候选后，Expand-Archive 解压到原先不存在的 `runtime/clean07-8e49f32`。新建 .venv、node_modules，未复制开发依赖、dist、数据库。Python 按哈希锁、only-binary 安装；npm ci 使用既有项目缓存、offline／ignore-scripts／no-audit，129 包；Chromium 使用项目 runtime/ms-playwright。未改全局配置。Git 文本归档的换行转换不改变规范 Git 内容，OpenAPI 和生成类型保持 LF。

| 最终候选检查 | 结果 |
| --- | --- |
| Python 哈希锁安装／pip check | 通过；No broken requirements found |
| npm ci／api:check／typecheck／build | 通过；JS 1,129.94kB／gzip 358.30kB |
| export-openapi --check | 通过 |
| python -m pytest -s | **128 passed**，314.74 秒；原 112 项＋本卡 16 项 |
| npm run test:e2e | **10 passed**，1.2 分钟；原 9 项＋本卡 1 项 |
| 0005 → 0006／重复迁移 | 两套旧模拟库通过；原 16 表旧列／行及 13 份原件不变，外键检查通过；已有采纳决定与父分析不变，升级后情景预览／保存／两 SKU 重排通过 |

## 业务与历史证据

测试通过 HTTP 操作真实临时数据库与工作进程，浏览器使用真实 React／Web／worker／Chromium，外部网络在自动化中禁用；来源、说明、账号与费用均为明确构造测试。

| 范围 | 可检查结果 |
| --- | --- |
| 目标与日期 | 选择精确 InputRecord，显示业务编号／来源／数量／stock_ref／原日期／目标范围；到仓与可售各自修改，其他供应不变；错原值 409，提前、同瞬间换时区表示、到仓晚于实际可售日、无变化或无时区时刻 422；不支持年份边界请求 422 |
| 预览 | 仅当前 SKU，复用原静态检查与精确计算；前后两个窗口 rank 都为空，不创建分析；任一编辑使旧预览失效，更换目标清空此前复核依据 |
| 仓储处理 | 沿用须有依据；替换须覆盖原全部仓库范围，保留区间／来源／plan 或 simulated／AUD每日金额／原引用／税费口径；未知费用保留销量，完整利润未知并暂缓 |
| 费用补齐 | 对有效覆盖输入重新静态检查，已移除仓储行的旧错误不再污染结果；未改 c_buy 缺失仍暂缓；来源附件范围与原 worker 一致；派生编号避开所有保留编号，不吞掉商品或单位费用依据 |
| 明确保存 | confirm 为 true 后才追加新任务，沿用原完整 SKU 范围／上下文／规则，对两类和两窗统一重排；固定原版本、父分析、目标记录、前后值、费用处理、创建人／UTC时间及假设 |
| 固定引用 | 原规范记录和原件不修改；父结果前后 HTTP 内容一致；旧 accepted 决定的编号／版本／分析／两窗结果／事件核验快照不变；新版本与分析只增加提示，不替换旧依据 |
| 来源与提交 | 新费用来源须复核；7 天不检查仅第 8–30 天使用的费用来源，30 天仍检查；完整发布、利润和来源门满足后新提交引用新分析；费用不足仍阻止提交 |
| 性质与用途 | 手工延期保持计划／模拟性质；模拟延期阻止正式业务，窗口内模拟费用也阻止，窗口外费用不错误污染短窗口；ordinary supervisor 可读，preview/save 403；CSRF 403、错用途 409、跨用途／版本对象 404 |
| 保存竞争与恢复 | 两个实际登录会话同时以同键保存，只产生一项；改参数同键 409；制造计算失败后，整次重试保留原情景；子情景按固定父链叠加，其他供应不变 |
| 指纹 | 两份相同业务输入使用不同内部 UUID，按相同延期重算后指纹一致；完整内部来源引用仍保留在结果中；原无情景 CSV／XLSX 计算路径与业务指纹不变 |

模拟案例为 `templates/scenarios-demo` 的两 SKU 五 CSV：0001 起点可售 0，两条各 20 件的计划分别在 10-16、10-20 可售。仅把第一条到仓改 11-09、可售改 11-10，第二条不变。原 7／30 天销量为 203/15、40；延期后为 29/5、89/3（5.80、29.67）。新仓储每日 AUD 2、覆盖完整 30 天时，仓储为 AUD 14／60，利润 AUD 38.20／207.00；保留每日 AUD 1 时仓储为 AUD 7／30。费用暂缺时销量仍可算，完整利润未知。

浏览器走上传 → 两 SKU 父分析 → 明确目标 → 费用不足预览 → 沿用预览 → 替换费用表单 → 明确保存 → 完整结果与父对比 → 中英切换／刷新 → 父历史。截图为本地模拟证据，不包含实际业务数据。

最终候选的情景元数据与对比截图已目视检查：日期变化、计划性质、模拟费用依据和 UTC 创建时间可读；7／30 天原值与新值保持分列，表格窄屏可横向滚动。

## 旧库升级与可复现位置

源库取自任务 06 固定候选的 `runtime/clean06-0326995/runtime/upgrade-check/{legacy-v1,ordinary-v2}`，先以只读连接核实所有规范输入 nature 为 simulated，再用 SQLite backup 和复制 private 创建隔离副本。原库及原私有文件均不写入。

最终检查的原始记录在 `runtime/clean07-8e49f32/`：`runtime-install-python.txt`、`runtime-install-node.txt`、`runtime-python-checks.txt`、`runtime-browser-checks.txt`、`runtime-upgrade-checks.txt`、`runtime-upgrade-results.json`；模拟截图在其 `runtime/screenshots/task07-{scenario,fixed-assumptions,comparison}.png`。升级脚本在该隔离目录 `runtime-upgrade-check.py`，只执行模拟副本。

## 边界

两轴预检最终 Standards 0、Spec 0；先前可行动项及修复见预检记录，不能把这个结论当独立验收。保留已有前端包体积、httpx／Starlette、网络阻断测试预期 UserWarning 及 Node 色彩输出告警，没有新增依赖或忽略失败。

本任务没有实际模型、外部数据发送、真实延期／仓储费用验证、真实预测效果或服务器部署；本地耗时不代表阿里云目标机达标。对话尚待 08／09，新情景没有改写已有对话；备份／完整恢复和目标机指标仍按后续卡处理。任务 08 仍需自己的“继续”或具体授权，未自动认领。
