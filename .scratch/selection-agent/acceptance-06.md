# 任务 06 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：用户在 05 完成后要求“继续”，承接 06 本地模拟实现、验证、两轴预检与提交。
- 干净起点：`dec0054d88533ceab7c9a8e6b31530f925e0d3f3`；认领 `cbed9a1`。
- 固定实现候选：`03269958b073df7616a83d472179c0ab57207992`。
- 结论：任务 06 本地实现与全新目录复现通过；本记录属于实现者验证及两轴只读预检，不是独立验收、完整 PRD、实际模型、真实来源或目标机验收。
- 业务约定：[queue-recovery.md](../../docs/queue-recovery.md)；预检：[preflight-06.md](preflight-06.md)。

## 固定对象与全新环境

Windows PowerShell，Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。无新增依赖；分析规则 recommendations-v2，输入仍兼容 selection-input-v1／v2；迁移新增 0005。

| 候选文件 | Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `e5e07366d5252272a2e82c65d5e70ddecc563de9` |
| frontend/src/api-schema.d.ts | `3537132193502231ff7e1c42335686ae669fc4e8` |
| migrations/versions/0005_queue_recovery.py | `f9c9e05e9c3f6ff6d7360b0d5bc6953ea9db5f2d` |
| tests/worker_probe.py | `d467a7509d205ccc793386102051130ac5e1aa8e` |

模拟 XLSX 原件 SHA-256 仍为 `697b9fe575b5e862bf1846f72f7194580a2c3dea07e159f880354e32353505c2`，模板／映射版本未变。新故障、时间推进、证据和账号均明确为构造测试。

git archive 固定候选后，Expand-Archive 解压到原先不存在的 runtime/clean06-0326995。全新 .venv／node_modules，没有复制开发环境、dist 或已有数据库。Python 按哈希锁、only-binary 安装；npm ci 复用项目已下载缓存、offline／ignore-scripts／no-audit，129 包；Chromium 复用项目 runtime/ms-playwright，没有修改全局配置。Git core.autocrlf 的文本归档换行转换不改变规范化 Git 内容；OpenAPI／生成类型按原属性保持 LF。

| 检查 | 结果 |
| --- | --- |
| Python 哈希锁安装／npm ci | 通过；无新增依赖 |
| python -m pytest -s | **112 passed**，203.68 秒；原 98 项＋本卡 14 项 |
| export-openapi --check／pip check | 通过；No broken requirements found |
| npm run api:check／typecheck／build | 通过；JS 1,115.69kB／gzip 354.64kB |
| npm run test:e2e | **9 passed**，44.8 秒；原 8 项＋本卡 1 项，真实 Web／worker／Chromium |
| 0004 → 0005／重复迁移 | 两套旧模拟库通过；原 14 表全部旧列／行不变，13 份私有原件不变，外键检查通过；旧采纳决定不变，升级后取消／失败／关联重试可走通 |

## 业务、竞争与实际进程证据

| 范围 | 预期与实际行为 |
| --- | --- |
| 取消权限与终态 | 仅发起人且具当前分析权限可取消 queued；他人 403，CSRF 403，空白键 422，错用途 409；取消后不领取、不提供完整结果，也不允许当失败重试 |
| 取消／领取竞争 | 两独立连接和真实 SQL 暂停点控制两种先后；竞争者等待期间第一条且唯一 SQL 是 BEGIN IMMEDIATE，没有提前保护读取。取消先则 worker 不领取；领取先则取消未执行并返回当前状态，最终只一个合法结果 |
| 整次重试／幂等 | 真实 SQLite 存储故障产生 failed 后，重试创建新编号和 retry_of_id，沿用原版本／日期／时区／SKU／来源／规则／假设；同键重放与两会话同时请求都只建一个任务，换操作同键 409。新上传不替换原重试依据 |
| 不可用旧规则 | RULE_UNAVAILABLE 失败保留；原规则不可运行时 retry 返回未执行，不用新规则冒充原规则；不新增任务或提交 |
| 100／101 与映射去重 | 100 为一批，101 为 100＋1 两批；商品额外来源映射仍只算一次 SKU。最后 SKU 价格较高时，在最终全局排名升到第一；所有 SKU 覆盖、无重复，名次不按批次重置 |
| 系统批次失败 | 第二批真实 SQLite INSERT 触发器注入故障，保留第一批 100 SKU／1 批进度；整次 failed、无 published_at／指纹，results 与 sku 均 409，候选提交被 analysis_incomplete 阻止 |
| 全暂缓 | 缺历史构造样本仍 completed，完整发布 1 个暂缓项、0 个正常推荐，不误判系统失败 |
| 运行中 Web／独占 | 两普通账号先后入队；第一批提交后实际进程暂停在下一事务之前，第二任务仍 queued；心跳继续更新，Web 可查看旧结果，主管可采纳旧候选。第二 CLI worker 拒绝启动，没有提前失败原运行记录 |
| 实际终止／失联 | 实际 kill 计算进程后，超过 10 秒服务报告 unavailable，任务持久状态仍 running 且界面明确服务不可用；不以心跳单独宣称原进程已终止或自动续算 |
| 重启／队列保留 | 新 worker 取得独占锁后原 running → ANALYSIS_INTERRUPTED，第一批进度保留、未完整发布；第二用户 queued 任务完成。旧已采纳决定、候选数值与核验事件不变；原失败可关联整次重试并完成 101 SKU／2 批 |
| 校验进程中断 | 实际 kill validating 进程后重启，原版本 VALIDATION_INTERRUPTED，五份原件及保存状态可下载并保持不变；下一 queued 上传继续校验至 ready |
| 心跳与页面 | 未启动、正常、正常停止、过期可区分；公共工作台覆盖导入排队／校验。浏览器在尚无 ready 版本时也看到服务状态；任务轮询在终态停止，服务健康单独刷新 |
| 时间口径 | 规范记录 INSERT 边界仅推进模拟时钟 20 秒，回归要求校验耗时含该 20 秒；所有阶段时刻与排队另列。固定负载从开始校验到全结果读完另用单调时钟，不剔除预先校验／落库成本 |
| 浏览器操作与双语 | 独立 8012／UUID 数据目录，不运行连续 worker，以明确模拟存储故障验证取消、失败、整次重试及新旧编号。中英切换保留关联原失败任务、批次 1／1、发布时间及利润 492.00 |

实际进程夹具 tests/worker_probe.py 只在测试中监听真实 SQL 边界，在批次已提交后或校验发布前等待，再由测试实际终止进程；不替换计算器或数据库，生产代码没有故障注入配置。心跳失联不是进程死亡证明，只有取得独占锁后的恢复才改变原运行终态。

## 全流程计时与兼容

固定 100 SKU／9,000 日销量／1,000 库存／800 费用的两格式完整回归已发布全部结果，业务指纹均保持 `8e43c97e2d1da61304c274359e9fd2eb8cdb7c5b6e3549c80f7ba1c7d2983915`。

| 格式 | 校验含落库（单调秒） | 开始校验至全部可读（单调秒） | 分析提交至全部可读（单调秒） |
| --- | --- | --- | --- |
| CSV | 1.576 | 3.949 | 2.373 |
| XLSX | 7.200 | 9.409 | 2.210 |

本轮与浏览器回归并行。这是单次本机观察，不是目标机规定三次、冷启动、2 人、1GB／OOM 或 30 秒／2 秒阈值验收；没有从完整指标中删除预先校验、提交或结果读取成本。

迁移探针在 runtime/clean06-0326995/runtime-upgrade-check.py／runtime-upgrade-results.json，使用上一固定候选下明确模拟库的只读 SQLite backup，然后仅在新目录副本执行迁移与命令；原库 SHA-256 保持不变。两套均比较全部 14 张旧表的旧列／行和 5＋8 份原件；其中保留 existing-product-v1／recommendations-v2 历史及一条已采纳记录，升级后再验证取消、失败与关联重试不改旧决定。

0005 保持外键开启，在同一 BEGIN IMMEDIATE 中暂缓检查，重建扩展状态所需的分析父表并按原 sequence／ID 重插；提交前 foreign_key_check 通过。旧批次没有记录则显示缺少旧批次信息，不编造分批历史。

## 预检、复现与限制

Standards 初次及增量剩余 0；Spec 两项 P2（校验页面心跳缺失、校验结束早于规范落库）均先复现失败再修复，复核剩余 0，见预检记录。开发时还修正 Node 夹具类型位置、异步上传／建任务等待和 loading 名称定位；未跳过动作或结果断言。

完整输出保留在 runtime/clean06-0326995/runtime-python-checks.txt 和 runtime-browser-checks.txt；截图 [任务取消与关联重试](../../runtime/clean06-0326995/runtime/screenshots/task06-queue-retry.png)。这些忽略目录中的运行证据仅供本机复核；Git 固定源码、测试、模拟样本、口径及结果记录。

本卡覆盖 AC01、AC02、AC10–AC13 及 PRD17.5 相关本地任务行为；101 只是分批边界，不是容量承诺。没有模型调用进入确定性发布路径；实际模型及 AI 替身故障联合检查随 08／09 实施，不把本卡当模型验收。

延期情景属 07，完整本地联合验收属 09；真实来源、税费／汇率、预测效果、实际 glm-4.7-flash、Ubuntu／补丁、阿里云上海 2 核 2GB、HTTPS、资源／OOM／目标机并发、完整备份恢复均未验证。未发送真实数据、调用模型或操作服务器。保留 TestClient 弃用、NO_COLOR 和前端单包告警，没有新的无漏洞结论。

最终证据提交仅更新本记录、任务和计划；应用、锁、生成类型和测试仍对应固定候选。
