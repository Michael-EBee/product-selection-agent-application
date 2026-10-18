# 任务 01：本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 批准对象：方案／计划 `096d8810302da878ec379fab74a58ff16dc7ba07`，用户授权任务 01 本地实现及审查后项目内隔离安装。
- 实现固定候选：`1916676fab6e1fb9408af962c34232919531c77b`，包含实现提交 `bb94ccc5edb19e1e6e1d8ef94536e1d24d98e610` 及 Windows 生成文件换行修复。
- 结论：任务 01 的账号、持久会话、用途权限与双语页面基础通路本地通过。这里是实现者执行的验证及两轴只读审查记录，不是完整 PRD 或项目独立验收。
- 启动说明：[README](../../README.md)；依赖采用记录：[dependencies-01.md](dependencies-01.md)。

## 环境、来源与固定对象

Windows PowerShell；Python 3.12.2，链接 SQLite 3.43.1；Node 24.19.0、npm 11.17.0。Python 使用项目 `.venv`，npm 使用项目 node_modules，Playwright Chromium 156 / v1248 使用忽略的项目内缓存。没有全局包安装、服务器操作、实际模型请求或真实业务输入。

Python 依赖按 `requirements.lock` 的完整版本／哈希、官方 PyPI 二进制 wheel 安装；npm 按 package-lock 完整性从官方 registry 安装且禁用安装脚本。当前审计报告 0 个已知 npm 漏洞仅为本次快照。直接版本及许可审查见依赖记录，不声称完成全部源码或供应链证明。

以下 Git blob 对象属于固定候选，避免 Windows 普通文本 CRLF 转换造成运行目录字节指纹不同：

| 文件 | Git blob |
| --- | --- |
| requirements.lock | `a56acf2bb365af3204afb352ee27a49693d29e42` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `bfc1e3871aa9ca3a9dee821fe894546762380c24` |
| frontend/src/api-schema.d.ts | `ce13a89ff7896bc945f4607801253134314e87b5` |

所有测试账号、密码与输入均为代码内明确标记的模拟值。HTTP 测试使用 pytest 临时数据库；浏览器使用随机 runtime/e2e-* 目录，演示脚本只允许空库预置，不覆盖已有账号。没有读取或提交用户真实数据库。

## 全新目录复现

从固定候选执行 `git archive --format=zip`，以 PowerShell `Expand-Archive` 解压到全新、事先不存在的忽略目录 `runtime/clean01-1916676`。没有复制开发目录的虚拟环境、node_modules、dist 或数据库。在该目录创建新 `.venv` 并按 README 执行以下入口：

| 检查 | 实际结果 |
| --- | --- |
| pip install --require-hashes --only-binary=:all: -r requirements.lock，指定官方 PyPI | 成功；全部按哈希锁安装 |
| pip check | No broken requirements found |
| npm ci --ignore-scripts，指定官方 registry | 成功；安装 129、审计 130 个包 |
| migrate → seed-demo → migrate | 三次成功；重复迁移不重建数据 |
| python -m pytest | **11 passed**，5.55 秒 |
| python -m selection_agent.cli export-openapi --check | 退出码 0 |
| npm run api:check | 退出码 0；生成类型与导出合同一致 |
| npm run typecheck | 退出码 0 |
| npm run build | 退出码 0；构建产物生成 |
| npm run test:e2e | **2 passed**，6.3 秒；真实回环 HTTP、SQLite 与 Chromium |

浏览器二进制复用同项目已审查的缓存；应用包、Python 环境、前端依赖和数据库均新建。此项证明本机 Windows 全新源码目录可复现，没有证明 Ubuntu 或目标服务器资源达标。

## 行为覆盖

| 任务要求 | 实际证据 |
| --- | --- |
| 预置账号、持久登录及退出 | HTTP 登录；新应用实例读取原 cookie；退出撤销服务端会话，旧 cookie 失效；无公开注册入口 |
| 普通角色、测试所有者及显式用途 | 正式用途维持普通角色；切到测试用途才出现所有者权限；再切回恢复普通权限；普通测试账号没有主管权限 |
| 越权与伪造 | 未获授用途返回 403，URL 与会话用途不一致返回 409；伪造所有者字段返回 422；未授权用途的 session 外键写入被拒绝 |
| 会话维护、安全及容量 | 到期／禁用／角色变更撤销访问；上限五个账号；Origin／CSRF、HttpOnly／SameSite／HTTPS Secure cookie；错误不回显假密码，API no-store |
| 连接与写事务 | 每个新连接核验外键，dispose 重建后仍开启；统一工厂及 BEGIN IMMEDIATE；真实 SQLite 锁竞争返回安全 503，解锁后原会话仍有效 |
| 迁移 | Alembic 0001 可重复执行，已有五个账号保留且仍可登录；未提供破坏性 downgrade |
| React 与双语 | Ant Design 组件 locale 和业务词条分别配置；真实浏览器检查登录错误、默认中文、English、用途切换、重载、退出及越范围提示 |
| 请求约定与合同 | 查询键含账号／用途；切换及退出取消旧查询并清空缓存；写请求不自动重试；类型来自 OpenAPI；503 实际行为和合同声明分别检查 |

上述范围约束针对当前已有的账号、授权、会话及工作区入口。数据版本／推荐／审批等业务对象、普通自审禁止及所有者自审行为尚未实现，随 02–09 对应卡验证。worker 尚未实现，后续须复用统一连接工厂；不把权限说明表当作业务功能。

## 失败、修复与两轴审查

- HTTP 流程先出现缺包／缺用途接口／缺维护入口的失败，再逐步实现到通过；SQLite 锁竞争曾返回 500，补存储异常映射后同一行为测试通过。
- Spec 轴发现 1 项 P2：已有 503 行为未进入 OpenAPI。新增合同测试先以 `KeyError: 503` 失败，再声明 `503 ErrorView` 并重导出后通过；审查者只读复核关闭该项，无新增发现。
- 首次对 `bb94ccc` 的全新导出触发 api:check 失败。核验确认仅是 core.autocrlf=true 将生成合同改成 CRLF；`.gitattributes` 仅对两个生成合同固定 LF。新候选全新导出后的合同检查、构建、测试均通过，未修改全局 Git 配置。
- Standards 轴：并行只读审查实现、未跟踪文件与项目规范，0 项发现；对 `1916676` 的换行规则增量复核也是 0 项发现。
- Spec 与 Standards 使用独立子代理，只读、不修复、不代跑测试。它们属于实现流程的两轴预检，不记作项目独立验收。

## 可见结果与限制

全新候选浏览器测试生成的[工作区截图](evidence/task01-workspace.png)已人工查看，中文、实际模拟账号、测试提示和未开放功能说明可见。截图 SHA-256：`dbb9bfb75c8968c7e67ce109732fb271dc93b76b9b91b7696fca2203c01579f8`。

- 构建保留约 1,041.31 kB（gzip 332.02 kB）的 JavaScript 单包体积警告，未通过提高阈值隐藏；首屏加载与目标机资源仍待测。
- Python 测试保留当前 Starlette 对 HTTPX TestClient 的弃用提示，以及外部网络拦截用例主动产生的预期警告；均未导致失败。
- SQLite 保持 rollback/delete 日志，3.43.1 未证实 WAL 修复，不启用 WAL。生产 Python 补丁、HTTPS 接入、备份恢复与目标机性能均未验证。
- 导入、推荐、来源核验、情景、业务审批和模型均未实现。本卡通过只覆盖 AC11／AC14／AC16 的基础；后续完整 AC、真实来源、真实模型及服务器结果分别留待对应任务。
- 下一项为任务 02。其依赖 01 已解决，仍为 draft／needs-triage，未获得本次实施授权，未开始。
