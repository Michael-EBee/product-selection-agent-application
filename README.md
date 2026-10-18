# 库存选品工作台

当前交付仅为任务 01：预置账号、持久会话、用途权限和最小中英文 React 页面。导入、推荐、来源核验、情景及审批尚未实现；界面权限表是角色授权说明，不能代表这些功能已可执行。

技术方向：FastAPI + SQLite + React / TypeScript + Vite + Ant Design。任务与验收见 [.scratch/selection-agent/plan.md](.scratch/selection-agent/plan.md)。

任务 01 的固定候选、全新安装结果、截图及未验证项见[本地验证记录](.scratch/selection-agent/acceptance-01.md)。

## Windows 本地启动

已验证环境为 Python 3.12.2、Node 24.19.0、npm 11.17.0。安装使用项目虚拟环境与 node_modules，不需要全局 npm 包。Python 哈希锁在 Windows / CPython 3.12 生成；Ubuntu 及生产解释器补丁、性能与部署仍未验证。

在仓库根目录的 PowerShell 执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: --index-url https://pypi.org/simple -r requirements.lock
Push-Location frontend
npm ci --ignore-scripts --registry=https://registry.npmjs.org/
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m selection_agent.cli migrate
.\.venv\Scripts\python.exe -m selection_agent.cli seed-demo
.\.venv\Scripts\python.exe -m uvicorn selection_agent.app:app --host 127.0.0.1 --port 8000
```

访问 <http://127.0.0.1:8000>。默认运行数据在忽略的 runtime 目录。seed-demo 仅可用于空数据库，已有账号时拒绝覆盖；重复执行 migrate 不删除账号或会话。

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

SQLite 使用回滚日志。当前链接版本 3.43.1 不启用 WAL；所有入口使用同一连接工厂，在每个新连接开启外键。后续 worker 尚未实现，必须复用该工厂。迁移为 Alembic 版本 0001；本卡不提供破坏性 downgrade，恢复流程在后续任务验证。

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

浏览器测试在独立 runtime/e2e-* 数据目录预置明确模拟账号、启动回环 8011，覆盖中英文、测试所有者与正式角色切换、重载会话、退出、错误及越范围访问。保留测试目录供诊断，不接触已有 runtime 数据库；自动化浏览器只允许 8011 网络请求。需先 build，且 8011 不得被已有服务占用。截图输出到 runtime/screenshots；测试失败记录也不进入 Git。

修改 API 后，根目录执行 `python -m selection_agent.cli export-openapi`（使用项目虚拟环境 Python），再在 frontend 执行 `npm run api:generate`；提交并复核 openapi.json 与生成类型的差异。前端类型来自后端契约，不手写平行身份合同。查询键区分用途及账号，切换／退出取消旧请求并清空缓存，写操作关闭自动重试。

## 依赖维护与边界

前端 package-lock.json 固定完整性，按锁安装并禁用安装脚本；安装前审查见 [.scratch/selection-agent/dependencies-01.md](.scratch/selection-agent/dependencies-01.md)。更新 Python 锁时使用：

```powershell
.\.venv\Scripts\python.exe -m piptools compile --allow-unsafe --strip-extras --generate-hashes --no-emit-index-url --index-url https://pypi.org/simple --output-file requirements.lock --pip-args "--only-binary=:all:" --quiet requirements.in
```

当前没有模型配置、真实数据导入、Amazon API、服务器访问或部署。正式来源、完整 AC、实际模型、目标机性能和恢复均按后续任务分别验收；本地账号通路通过不代表整个选品 Agent 已实现。
