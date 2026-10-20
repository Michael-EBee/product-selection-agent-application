# 库存选品工作台

当前提供账号／用途、五组模板导入、两类商品推荐及来源复核／团队决定：已有商品销售优先级与待验证的新上架候选，含 7／30 天结果、七项费用、独立排名、历史滚动周、精确依据与固定历史。主管可追加来源复核、采纳／驳回，选品人员可提交、撤回和关联重新考虑；队列取消、100 SKU 分批、心跳、中断失败、关联整次重试、延期情景及本地替身解释已实现，完整备份恢复仍待后续任务。

技术方向：FastAPI + SQLite + React / TypeScript + Vite + Ant Design。任务与验收见 [.scratch/selection-agent/plan.md](.scratch/selection-agent/plan.md)。

冻结手算／边界、100／101 SKU 和情景对话材料见 [acceptance-v1](templates/acceptance-v1/README.md)。本地综合演示、逐项验收和两人负载／资源测量入口见 [本地综合演示与验证](docs/local-acceptance.md)；安装完成后可运行 `.\tools\verify-local.ps1 -Measurements`。实际模型、真实来源、预测效果与目标机结果分别保留。

任务 01 的固定候选、全新安装结果、截图及未验证项见[本地验证记录](.scratch/selection-agent/acceptance-01.md)。

## Windows 本地启动

已验证环境为 Python 3.12.2、Node 24.19.0、npm 11.17.0。安装使用项目虚拟环境与 node_modules，不需要全局 npm 包。Python 哈希锁在 Windows / CPython 3.12 生成；Ubuntu 及生产解释器补丁、性能与部署仍未验证。

在仓库根目录的 PowerShell 执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: --index-url https://pypi.org/simple -r requirements.lock
Push-Location frontend
npm ci --ignore-scripts --registry=https://registry.npmjs.org/ --cache ../runtime/npm-cache
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m selection_agent.cli migrate
.\.venv\Scripts\python.exe -m selection_agent.cli seed-demo
.\.venv\Scripts\python.exe -m uvicorn selection_agent.app:app --host 127.0.0.1 --port 8000
```

访问 <http://127.0.0.1:8000>。默认运行数据在忽略的 runtime 目录。seed-demo 仅可用于空数据库，已有账号时拒绝覆盖；重复执行 migrate 不删除账号或会话。

另开同目录 PowerShell 运行导入／分析 worker（与 Web 使用同一个 SELECTION_DATA_DIR）：

```powershell
.\.venv\Scripts\python.exe -m selection_agent.cli worker
```

Web 与 worker 各只运行一个实例；worker 用操作系统文件锁防止同目录重复启动。没有 worker 时上传／分析会排队。工作台持续显示计算服务心跳；每秒更新，超过 10 秒显示失联／不可用，包含导入校验阶段。重启取得独占锁后，将正在校验或计算的任务标为中断失败，排队保留；Web 重启把未完成接收标为中断。`worker --once` 优先处理一个待校验版本，没有待校验版本时处理一个分析。

分析任务按持久序号串行领取，每批 100 个独立 SKU，进度与完整发布分开；全部批次完成后统一排序再发布。本人可取消排队任务，处理中不能取消；失败可按原版本／条件／规则整次重试，新任务关联原失败记录，不恢复批次检查点。旧失败、部分进度和决定保持历史。界面分别显示接收、校验、入队、执行和发布时刻及校验＋执行耗时；完整本地测量另用单调时钟包含规范记录落库、提交和结果读取。约定和演示见 [队列、分批与恢复](docs/queue-recovery.md)。

从页面下载固定 XLSX 或五组 CSV 空模板／明确模拟样本，填好五组后一次上传，可附私有来源文件。模板说明见 [templates/selection-v1/README.md](templates/selection-v1/README.md)，完整字段、条件和阈值见 [docs/import-contract-v1.md](docs/import-contract-v1.md)。总上限 10,000,000 字节包含附件；真实业务样本尚未验证。样本评估示例为 2026-10-16，不自动用运行机器的今天套用。

版本静态可分析不代表全部 SKU 可算，更不代表来源已核验。每版有原始定位、来源范围、字段性质、暂缓 SKU、实际保存字节及 SHA-256。相同文件重新上传仍是新版本；补正须完整重传，历史保持不变。失败版本不提供可供分析的规范记录。默认导入保留 50MB 磁盘余量，空间不足拒绝新写，不删除历史。

在静态可分析的版本页选择评估日、IANA 时区、SKU 及逐 SKU 历史来源，发起分析；新候选须显式填写有限非负的需求系数、依据和性质。默认看 30 天，可切换 7 天及推荐类型，两类分别排名。点商品查看历史滚动期间、库存位置、原币／汇率依据、七项费用、精确分数及逐日轨迹。日期不自动取今天，周变化不调整基线，两窗口不能相加；新版本来源从待核验开始，构造输入及结果明确标记模拟。

主管在版本页点击具体来源，填写方法、材料、范围、映射、性质、缺失／冲突、结论和限制，追加复核。选品人员刷新核验状态后，在 SKU 详情提交当前候选；主管在“团队候选与决定”刷新、打开待审记录，核对固定分析两窗口和来源依据，填写理由后采纳／驳回。旧分析报告保持生成时的核验风险，当前状态以来源复核及候选检查为准；后来的冲突阻止受影响新动作，同时保留历史决定和当时的原核验引用。模拟流程仅在测试用途提交。操作与事务约定见 [来源复核与团队决定](docs/source-review-decisions.md)。

下载“两类商品模拟 XLSX／CSV（v1）”，按 [演示说明](templates/recommendations-demo/README.md) 选择来源及系数 0.5，可复现已有商品 30 天销量 58／利润 AUD 492.00、新候选第 8 天可售后销量 46／利润 AUD 384.00；7 天新候选无供应暂缓且利润 −7.00。详细规则见 [两类推荐与周参考](docs/product-recommendations.md)。

延期情景在 SKU 详情逐条指定供应记录，独立确认到仓／可售日期及仓储处理；预览不保存，明确保存后按父分析全部 SKU 重算。原数据、父分析和旧决定不变，普通主管只读。操作和模拟案例见 [延期情景与固定历史](docs/delay-scenarios.md)。

已完成分析可选择商品、主题和必要历史发起解释／追问。默认关闭模型访问，显示未配置；显式本地 `SELECTION_AI_MODE=stub` 才生成“模拟回复／测试替身”，需另开相同配置的 `python -m selection_agent.cli ai-worker`。AI 队列与业务 worker 独立，失败可手动关联重试，固定结果和审批继续可用。发送白名单、审计、60 秒期限和自由文本检查限制见 [固定分析的解释与追问](docs/ai-explanations.md)。

日内可售时刻使用兼容扩展 [selection-input-v2](docs/import-contract-v2.md)，界面选择“包含日内时刻”后下载对应模板；v1 默认及历史不变。计算规则、持久任务和 API 见 [商品分析](docs/product-recommendations.md)。评估前检查 API `POST /api/workspaces/{scope}/versions/{id}/context-checks` 仍可独立使用，明确 `evaluation_date`、`timezone`、`skus`、逐 SKU `history_sources` 与 `assumptions`；只检查条件，不生成推荐。

演示账号为 `demo_selector`、`demo_supervisor`、`demo_owner`，均只获测试用途。**演示假密码统一为 `DEMO_ONLY_Local_Test_123`，仅用于本机模拟演示，不能作为真实账号凭据。** 最后一个账号在测试用途具有所有者权限，仍记录同一个实际账号。应用不提供公开注册或浏览器角色修改。

## 账号维护与配置

真实账号通过本机维护命令创建，密码交互输入两次、不回显，不通过命令参数、环境变量或日志传递：

```powershell
.\.venv\Scripts\python.exe -m selection_agent.cli create-user YOUR_USERNAME --role selector --scopes formal test
.\.venv\Scripts\python.exe -m selection_agent.cli configure-user YOUR_USERNAME --role supervisor --scopes formal
```

配置命令完整指定角色和用途；`--test-owner` 仅给维护者明确指定的测试所有者，`--disabled` 禁用。configure-user 撤销该账号所有现有会话；重新登录后按新授权工作。首版总账号数含所有者不超过 5，不提供删除业务历史入口。

可用配置为 `SELECTION_DATA_DIR`（数据目录）与 `SELECTION_PUBLIC_ORIGIN`（精确访问源）。默认源为 `http://127.0.0.1:8000`；使用 localhost 时须相应设置为 `http://localhost:8000`。非本机 HTTP 源拒绝启动；HTTPS 源使用 Secure cookie，但这不代表已完成生产接入与安全验收。原始凭据、数据库、缓存和运行数据不提交 Git。

需要前端热更新时，在启动后端前设置 `SELECTION_PUBLIC_ORIGIN=http://127.0.0.1:5173`，在 frontend 执行 `npm run dev`，从 5173 访问；Vite 将 `/api` 代理到 8000。浏览器 Origin 必须与配置相同，禁止用关闭来源检查的方式处理地址不一致。

SQLite 使用回滚日志。当前链接版本 3.43.1 不启用 WAL；Web、worker、迁移与维护命令均复用连接工厂，在每个新连接开启外键。Alembic 当前版本 0007：0005 扩展取消／关联重试、批次和心跳，在同一立即事务内重建分析父表并核对外键；0006／0007 分别追加情景和 AI 请求表，保持原账号、输入、结果、复核与决定。不提供破坏性 downgrade，完整备份恢复在后续任务验证。

## 验证与契约

根目录执行 Python 检查及导出的 OpenAPI 一致性检查：

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m selection_agent.cli export-openapi --check
.\.venv\Scripts\python.exe -m pip check
```

Python 测试使用独立临时数据库，禁止外部连接，只放行 Windows 异步运行器需要的回环地址。HTTP 流程覆盖会话、角色／用途、CSRF、禁用／到期、迁移、容量及锁竞争；数据库约束测试验证新连接和未授权父子引用。

前端目录执行：

```powershell
npm run api:check
npm run typecheck
npm run build
$env:PLAYWRIGHT_BROWSERS_PATH = (Join-Path (Resolve-Path ..).Path 'runtime/ms-playwright')
npx --no-install playwright install chromium
npm run test:e2e
```

浏览器测试在独立 runtime/e2e-* 数据目录预置明确模拟账号、启动回环 8011，覆盖中英文、用途／角色、导入、推荐、来源复核、决定、历史及本地替身解释。队列回归另用回环 8012，AI 恢复用 8013，情景／AI／双语联合回归用 8015，官方通路未配置检查用 8016，均是独立 runtime 子目录并手动控制 worker。端口已占用即拒绝。浏览器每个流程只允许其所属回环源，不接触已有 runtime 数据库。需先 build，且 8011／8012／8013／8015／8016 均不得被已有服务占用；测量入口另用 8014。截图和失败记录不进入 Git。

修改 API 后，根目录执行 `python -m selection_agent.cli export-openapi`（使用项目虚拟环境 Python），再在 frontend 执行 `npm run api:generate`；提交并复核 openapi.json 与生成类型的差异。前端类型来自后端契约，不手写平行身份合同。查询键区分用途及账号，切换／退出取消旧请求并清空缓存，写操作关闭自动重试。

## 依赖维护与边界

前端 package-lock.json 固定完整性，按锁安装并禁用安装脚本；安装前审查见 [.scratch/selection-agent/dependencies-01.md](.scratch/selection-agent/dependencies-01.md)。更新 Python 锁时使用：

```powershell
.\.venv\Scripts\python.exe -m piptools compile --allow-unsafe --strip-extras --generate-hashes --no-emit-index-url --index-url https://pypi.org/simple --output-file requirements.lock --pip-args "--only-binary=:all:" --quiet requirements.in
```

导入新增依赖审查见 [dependencies-02.md](.scratch/selection-agent/dependencies-02.md)，本地实现证据见 [acceptance-02.md](.scratch/selection-agent/acceptance-02.md)。

模型默认 disabled，可用本地 stub 演示；任务 10 已准备固定官方 `glm-4.7-flash` 适配器与无网络预检，发送仍默认关闭，实际服务尚未验证。模型调用仅限遵守平台现行规则的非商业个人研究、学习和开发测试，不扩大为实际业务决策或商业服务授权；使用标准 API Key，由服务器 `ZAI_API_KEY` 注入，配置及条件见 [调用前检查](docs/glm-preflight.md)。当前没有 Amazon API、真实业务样本验证、服务器访问或部署。最终交付目标仍是阿里云上海 Ubuntu 24.04、2 核 2GB 的浏览器应用；本地结果不替代任务 12 的目标机性能／HTTPS／资源／恢复验证。保留前端约 1.14MB 单包警告及 TestClient 弃用提示；完整 AC、真实来源、模型和恢复分别验收。
