# 任务 02 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：已批准方案／计划 `096d8810302da878ec379fab74a58ff16dc7ba07`；用户要求按计划开始并开启专门工程窗口，从 02 开展本地模拟实现。实际模型、真实业务数据外发和服务器操作未发生。
- 固定实现候选：`ccffa4bb703c8c44f434c5e213d86c19945bbf81`，继承初版 `6c3ce2a9cf458464e0ef6344b463c04801f98773` 并修正单文件超限提示；起点为干净的 `be823312f7e50a4464a2db36cfb7f4c58dc37941`。
- 结论：任务 02 本地实现与规定模拟输入验证通过。此为实现者验证及两轴只读预检，不是项目独立验收、完整 PRD、真实来源或目标机验收。
- 字段合同：[selection-input-v1](../../docs/import-contract-v1.md)；样本：[模板目录](../../templates/selection-v1/README.md)；预检：[preflight-02.md](preflight-02.md)；启动：[README](../../README.md)。

## 固定对象与环境

Windows PowerShell；Python 3.12.2、SQLite 3.43.1（回滚日志）、Node 24.19.0、npm 11.17.0。新增 openpyxl 3.1.5、et-xmlfile 2.0.0、defusedxml 0.7.1、tzdata 2026.5，安装前来源／许可／兼容核对见 [dependencies-02.md](dependencies-02.md)。前端锁未更换，所有安装位于项目 `.venv`、node_modules 和 runtime 缓存。

| 候选中的文件 | Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `72e131931826f1c6aaef29a6bd6d9e317f22310c` |
| frontend/src/api-schema.d.ts | `524fe6b908b8d5bc62ae5b37a16e0a99c8121976` |
| docs/import-contract-v1.md | `12933453e77d855cd67b3d1d224347cb597ce1de` |
| templates/selection-v1/simulated.xlsx | `ab25156afb27bc7d7a84510d8e13c9145df2f825` |
| templates/selection-v1/blank/template.xlsx | `f954921176c59d9fc2a8d68b20b5452e74ad8f25` |

模拟 XLSX 原件 SHA-256：`697b9fe575b5e862bf1846f72f7194580a2c3dea07e159f880354e32353505c2`。CSV 文本在不同 checkout 可能有 CRLF／LF 差异，原件完整性按实际接收字节留存，业务等价性按规范值指纹比较；不要求不同格式的原件文件哈希相同。

单 SKU 模拟输入的规范 SHA-256：`d1c3233e06efdabe867a2e986b5ed9b3adf5107ec18c4c5ca1853340a6fe6ed3`。

## 全新源码目录复现

用 `git archive --format=zip` 固定候选并以 `Expand-Archive` 解压到原先不存在的 `runtime/clean02-ccffa4b`；初版另留 `runtime/clean02-6c3ce2a`。两次均未复制开发虚拟环境、node_modules、dist 或数据库；重新创建 `.venv`、按 Python 哈希锁和 npm 完整性锁安装。下载缓存按锁校验后复用，浏览器二进制复用项目已有的 `runtime/ms-playwright`。

| 检查 | 实际结果 |
| --- | --- |
| pip install --require-hashes --only-binary=:all: --index-url https://pypi.org/simple -r requirements.lock | 成功，含 4 个新增依赖，未改全局环境 |
| npm ci --ignore-scripts --registry=https://registry.npmjs.org/ --cache ../runtime/npm-cache | 成功，安装 129／审计 130 个包；本次审计 0 个已知漏洞仅为快照 |
| python -m pytest | **43 passed**，39.42 秒；32 项导入相关＋原 11 项基础检查（初版为 30.63 秒） |
| python -m selection_agent.cli export-openapi --check | 通过 |
| pip check | No broken requirements found |
| npm run api:check／typecheck／build | 均通过，生成静态产物 |
| npm run test:e2e | **4 passed**，17.8 秒；独立临时数据库、真实回环 Web／worker 进程和 Chromium（初版为 14.7 秒） |
| migrate → seed-demo → migrate | 均成功，重复迁移保留模拟账号 |
| 已有 0001 库升级 0002 | 单独创建 0001 模拟账号与会话，再迁移；旧 cookie 仍能读取原身份，新版本列表可读，未重建账号 |

首次 npm 安装实际失败：机器默认缓存 `D:\Program Files\nodejs\node_cache` 返回 EPERM，并出现解包 ENOENT。未提权或改全局设置；改为项目 runtime 缓存后成功，README 同步参数。最终候选重新独立安装时通过 `--cache ../../clean02-6c3ce2a/runtime/npm-cache` 复用第一次的受锁校验下载缓存，环境及 node_modules 仍新建。最终证据提交只补文档／状态；应用、锁及测试代码仍为上述固定候选。

测试禁止外部网络；pytest 对测试网地址的连接尝试被 pytest-socket 阻止，产生预期的保护提示。保留 TestClient 关于 httpx 的弃用提示、浏览器 NO_COLOR 提示及 Vite 大于 500kB 单包警告；最终 JS 约 1,062.07kB／gzip 339.84kB，未以关闭告警冒充已优化。

## 输入与行为证据

| 范围 | 已验证结果 |
| --- | --- |
| XLSX／CSV 等价 | HTTP 实际接收一份五表 XLSX、五份归组 UTF-8 CSV；规范指纹相同，0001 前导零、明确零销量／零费用及字段性质保留 |
| 版本／原件 | 相同文件重传产生新 ID；旧记录数不增长；原件可下载且字节一致、SHA-256 和保存范围可回看，终态不可重写 |
| 文件错误 | 缺组、坏表头／行、非法 UTF-8、公式／宏／外链、XML 实体、压缩炸弹、异常稀疏坐标均不可分析，不发布规范记录 |
| 错误分层 | 缺标题提示并回退 SKU；未知费用与明确零不互换；准确可归属的关键问题暂缓相应 SKU，未定位的坏行升为文件失败 |
| 来源范围 | 来源商品按完整系统／卖家／市场／渠道关联；不同卖家同标识不误合并；已知来源范围缺陷只暂缓相关 SKU |
| 重叠销量 | 未解释的 use 行重叠暂缓；明确互斥分区及依据／reference 选择可保留，不静默累加 |
| 库存／供应 | 合法批次拆分保留；同一瞬间跨偏移重复货量、跨快照重复计划、超过可分配量、未知可售日期、起点调整与同刻矛盾均分开处理 |
| 字段性质 | quantity、sellable_quantity、snapshot_at、adjustment_quantity、adjustment_at 等库存事实不能由 plan 冒充；预计日期仍独立保留计划性质 |
| 条件报告 | 固定 D／IANA 时区／SKU／历史来源／假设后另存；改变 D 导致历史、起点、费用覆盖重新报告，旧报告不改；分段历史并集完整时可通过 |
| 来源核验 | 格式通过、声明 business 或模拟样本均不自动完成核验；本任务没有来源核验写接口 |
| 权限与文件 | 匿名下载 401、跨用途／跨版本拒绝、主管导入拒绝、路径穿越文件名拒绝；私有 HTML 附件以 attachment／octet-stream 下载，非静态页面执行 |
| 接收／空间 | 含附件总上限拒绝，恰好 10,000,000 字节可完整接收；短接收保留 3 字节的实际部分原件，重启中断保留；保留空间不足拒绝新版本，旧版本仍可读 |
| React | 选品人员五组上传、校验终态、来源待核验、行字段定位、私有下载、坏 XLSX 原因、语言切换与重载通过；原账号流程继续通过 |

本机可复现截图在忽略目录：[任务 02 页面](../../runtime/clean02-ccffa4b/runtime/screenshots/task02-import.png)，由浏览器测试重新生成；不含真实业务数据。

## 固定负载与结论边界

固定候选的完整 Python 检查包含同业务两种格式的 **100 SKU、9,000 条日销量、1,000 条库存／供应、800 条成本、1 条来源**；两者 ready、无暂缓，尾页第 9,000 行可读、规范指纹相同，无截断／丢行。

开发阶段该单项测试实测：CSV 1,736,783 字节，校验开始至读取版本约 0.688 秒；XLSX 589,251 字节，约 2.938 秒。最终候选全套重新通过同一负载用例。上述是本机导入验证观测，不是完整推荐耗时、PRD 30 秒性能验收、两用户并发或目标机资源达标证据。

任务 02 覆盖 AC01–AC03、AC06、AC16 的输入条件及 17.5 上传分层；不据此宣布这些 AC 的推荐数值／团队提交／核验全流程完成。任务 03 才接确定性推荐，05 接来源核验和决定，06 接完整任务队列／心跳／重试，09 接综合本地验收。

未验证：真实 Amazon／ERP 与税费／汇率映射、真实预测效果、实际 glm-4.7-flash、Ubuntu／目标 Python 补丁／SQLite 补丁、上海 2 核 2GB 服务器、HTTPS、1GB／OOM／并发目标、完整备份恢复。最终交付仍围绕该服务器浏览器访问目标；未访问或部署目标机，没有真实业务输入或数据外发。
