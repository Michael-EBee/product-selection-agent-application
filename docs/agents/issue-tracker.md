# Issue tracker: Local Markdown

本仓库使用 `.scratch/` 下的 Markdown 文件记录任务与规格。承载项目事实的文件必须由本仓库 Git 跟踪；写入前检查忽略规则。

## 文件约定

- 每个功能使用 `.scratch/<feature-slug>/`。
- 规格文件为 `.scratch/<feature-slug>/spec.md`。
- 实现任务分别写入 `.scratch/<feature-slug>/issues/<NN>-<slug>.md`，从 `01` 编号，不合并为单个任务文件。
- 每个任务顶部用 `Status:` 记录状态；triage 标签见 `triage-labels.md`。
- 评论与讨论追加到文件末尾的 `## Comments`。
- Skill 要求发布到 tracker 时，在对应目录创建文件；要求读取任务时，读取指定路径或编号的文件。

## Wayfinder 约定

- 地图为 `.scratch/<effort>/map.md`，记录 Notes、Decisions-so-far 和 Fog。
- 每个问题单独写入 `.scratch/<effort>/issues/NN-<slug>.md`。
- `Type:` 使用 `research`、`prototype`、`grilling` 或 `task`；`Status:` 用于记录 `claimed`、`resolved` 等状态。
- `Blocked by: NN, NN` 记录依赖；全部依赖 resolved 后才可开展。
- 从开放、未被阻塞、未认领的任务中，优先选择编号最小者；开始工作前保存 `Status: claimed`。
- 解决后追加 `## Answer`，保存 `Status: resolved`，并在地图的 Decisions-so-far 中追加结论和文件链接。

Tracker 状态不授予实现或外部写入授权。
