# ADR-0001：FastAPI 与 React 独立前端

Status: accepted

日期：2026-10-17。

## 背景

PRD v1.0 已批准，当前仓库没有应用实现。首版包含文件导入、推荐列表与详情、来源核验、审批、延期情景及对话；目标约 100 SKU、5 个以内账号、2 人同时使用，计划目标机为 Ubuntu 24.04、2 核 2GB，尚未验证。

本会话先提出 FastAPI 服务端页面，用户要求“先比较技术栈再定”。比较三种路径后，用户明确选择“B：FastAPI + React，独立前端”。

## 比较

| 路径 | 优点 | 代价 |
| --- | --- | --- |
| A：FastAPI + 服务端页面与原生 JS | API／计算接近，前端工具链少 | 认证、会话、权限、迁移需组合，复杂页面状态需自行组织 |
| B：FastAPI + React / TypeScript | 列表、对话、情景对比组件化；前后端契约清楚 | 两套工具链，需要接口类型同步和前端状态维护 |
| C：Django + 服务端页面 | 内置认证、会话、ORM 与迁移，适合数据和审批流程 | 框架约定更多，复杂交互仍需 JS，独立 API 要另作设计 |

比较是工程判断，没有三种实现的耗时或资源实测。用户选择 B，不将推荐 C 的意见记录为决策。

## 决策

采用 FastAPI 后端和 React / TypeScript 独立前端；先以 SQLite 作为本机数据库，确定性计算模块独立于 UI、存储及模型。前端可在开发／构建环境产出静态资源，同源部署，不要求目标机常驻 Node。

2026-10-17 补充确认：用户提出一周内尽快实现、同时体现工程化，目前没有 React／Vue 经验，主要由 Codex 协助。复核 React + Ant Design、Vue + Element Plus、服务端模板后，确认保留 React，并固定前端组合为 **React + TypeScript + Vite + Ant Design + React Router + TanStack Query**。基础组件、服务端数据状态与页面临时状态职责分开，少量业务样式补充；以本地模拟业务闭环为一周目标，完整 PRD 验收范围保留。

React 与 Vue 对当前常规工作台均可行，没有本项目实测证据证明某框架必然更快。选择现成 React 组合用于减少自行编写表格、表单、状态反馈及请求生命周期代码；工程化成果按类型契约、持久闭环、权限／恢复测试及可重复启动证据评价。

本记录固定的是技术方向与上述前端组合。具体依赖版本、存储模式、进程、鉴权与测试细节见 [待评审技术方案](../../.scratch/selection-agent/technical-design.md)；这些细节不因本 ADR 的 accepted 自动获批。没有授权应用代码、安装、实际模型调用或部署。

## 后果与复核条件

- 后续实施需要 Python 与前端构建两套锁定环境，并验证 OpenAPI 与 TypeScript 契约一致。
- 角色、自审、测试隔离、来源核验与计算都在服务端检查，React 隐藏按钮不能替代权限。
- SQLite 的事务和已知修复情况需按实际链接库核对；性能不达标时先报告证据及取舍，不凭文档保证 2GB 足够。
- 如后续引入 Node 服务端渲染、替换数据库或改变部署拓扑，应追加决策及验证，不能把当前选择解释为无限扩展授权。

## 依据

- [产品规格](../../.scratch/selection-agent/spec.md)，固定基线 `384869b499046238c92828d65813f3d9dfbbe534`。
- [FastAPI 模板能力](https://fastapi.tiangolo.com/advanced/templates/)、[Django 认证能力](https://docs.djangoproject.com/en/5.2/topics/auth/default/)、[React 自建应用](https://react.dev/learn/build-a-react-app-from-scratch)、[Vite 构建](https://vite.dev/guide/build.html)，2026-10-17 只读核对。
- [用户指定的前端选型分享会话](https://chatgpt.com/s/cx_6ad2e3caa4a48191b34d5adee49c9851)：常规表格／表单／审批优先结合经验及工具选择；本会话通过浏览器读到正文，再核对官方资料，不作为实际开发速度证据。
- [Ant Design 表格](https://ant.design/components/table/)、[表单](https://ant.design/components/form/)、[组件语言配置](https://ant.design/components/config-provider/)、[TanStack Query](https://tanstack.com/query/latest/docs/framework/react/overview)、[Element Plus 表格](https://element-plus.org/en-US/component/table.html)，2026-10-17 只读核对。

## Comments

2026-10-17：用户在三种具体备选比较后选择 B；本记录仅保存该技术方向及相应代价，不声明任何应用或资源验证通过。

2026-10-17：用户要求参考分享回答重新评估 React，补充一周交付和工程化目标，并确认两种框架均不熟；对保留 React、采用成熟组件及请求管理组合的具体建议回复“好的”。据此追加前端组合决策；没有把该回复扩展为整套技术设计、所有任务或实现／安装／外部操作授权。
