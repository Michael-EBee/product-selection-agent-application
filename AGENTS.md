## Agent skills

### Matt engineering path

For engineering requests in this repository, read the installed `ask-matt` Skill to choose the applicable path, then read only the selected Skill. Follow this repository's tracker and approval rules; this routing rule grants no implementation or external-write authorization.

### Issue tracker

任务与规格使用本地 Markdown，保存在 `.scratch/` 并由本仓库跟踪。见 `docs/agents/issue-tracker.md`。

### Triage labels

使用五个默认 triage 标签。见 `docs/agents/triage-labels.md`。

### Domain docs

采用 single-context：根目录 `CONTEXT.md` 和 `docs/adr/`。见 `docs/agents/domain.md`。

### 阶段与会话

按用户 2026-10-26 指令，阶段切换时开启新的项目会话；同一阶段内继续已有会话。01–09 属本地实现阶段，10–12 合并为验证阶段，可在当前会话推进；13 属真实预测回测阶段，进入时另开会话。当前已在 10–12 阶段，不重复新建验证会话。

到达下一阶段前，先将当前结果、未验证项和所需外部条件固定到本仓库的计划、任务卡及证据记录。新会话引用这些固定 Git 对象，不复制一套平行项目摘要。创建项目会话时重新解析当前项目，起始指令写明任务范围、约束和证据入口；启动新会话不代表依赖、数据或外部操作授权自动满足。未满足 13 的前置条件时不提前执行回测。
