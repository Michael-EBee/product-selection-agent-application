# 任务 01：安装前依赖审查

Status: reviewed

日期：2026-10-18；执行授权对象：`096d8810302da878ec379fab74a58ff16dc7ba07` 的任务 01。

## 来源与版本

安装前只读读取 PyPI 项目／发行元数据及 npm 官方 registry 的版本、源仓库、许可、运行要求与直接包安装脚本。Python 直接依赖固定在 requirements.in，前端直接依赖固定在 package.json；完整解析结果随后写锁文件，锁文件不代表安全保证。

| 组 | 审查的直接版本 | 来源／许可 |
| --- | --- | --- |
| 后端 | FastAPI 0.143.3、Uvicorn 0.54.0、SQLAlchemy 2.1.5、Alembic 1.20.0、argon2-cffi 25.1.0 | [PyPI](https://pypi.org/) 对应项目指向官方仓库；MIT，Uvicorn 为 BSD-3-Clause |
| Python 验证／锁定 | HTTPX 0.28.1、pytest 9.1.1、pytest-socket 0.8.1、pip-tools 7.6.2 | PyPI 对应官方项目；MIT／BSD 系列 |
| 界面 | React／React DOM 19.3.1、Ant Design 6.6.6、React Router DOM 7.18.4、TanStack Query 5.104.4 | [npm registry](https://registry.npmjs.org/) 元数据指向各官方仓库；MIT |
| 前端工具 | Vite 8.3.4、React 插件 6.1.2、TypeScript 5.9.3、React 类型 19.3.0、openapi-typescript 7.13.0、Playwright 1.64.1 | npm 官方项目；MIT／Apache-2.0 |

直接 npm 包没有 preinstall／install／postinstall；传递依赖仍需锁定并检查。先以 package-lock-only／ignore-scripts 解析，检查脚本、许可及 audit，再安装已解析锁；不运行任意脚手架。Python 优先使用官方二进制 wheel 并用哈希锁安装，避免本机编译不明源代码。

## 环境与风险处置

- 本机 Python 3.12.2、Node 24.19.0、npm 11.17.0；直接包的 Python／Node 要求兼容，但实际组合仍须安装后测试。
- Python 链接 SQLite 3.43.1，无 WAL 修复证据，显式保持回滚日志；每连接开启外键。该解释器补丁版本较早，本轮不改全局 Python；目标生产环境补丁／性能未验证。
- 仅项目 `.venv`、frontend/node_modules 与项目内浏览器缓存安装；不安装全局包、不运行真实模型、不发送业务文件或凭据。请求仅到官方包源及必要的浏览器发行源。
- 本次是来源、许可、范围与安装行为的有界审查，不声称完成全部传递源码或供应链漏洞证明；已知实际失败／告警要保留并处理，不用强制升级掩盖。

## Comments

2026-10-18：审查先于依赖安装；用户已明确允许任务 01 的项目内隔离安装，审查无新增范围外操作时继续，不重复索取同一授权。

2026-10-18：首次只解析锁文件发现 openapi-typescript 的 TypeScript ^5.x peer 约束，与最新 7.0.2 冲突；未实际安装前端包。再只读核对官方 registry 的 5.9.3（Apache-2.0、Node >=14.17、无直接依赖）后固定该版本，不使用 --force 或 legacy-peer-deps 绕过约束。Windows ASGI 测试运行器需回环自管道，测试只放行 127.0.0.1／::1，外部连接保持阻止。

2026-10-18：锁文件解析含 155 个 npm 条目，实际本机安装／审计 130 个条目；resolved 全部为 registry.npmjs.org，唯一安装脚本标记属于 macOS 可选 fsevents，全部按 ignore-scripts 安装。npm audit 当时报告 0 个已知漏洞，不作为长期保证。Python 锁包含 pip／setuptools 在内的传递版本及哈希，pip check 通过。Playwright 浏览器从 cdn.playwright.dev 安装到项目 runtime/ms-playwright，不安装全局浏览器。
