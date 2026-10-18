# 任务 08 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：用户在 07 完成后要求“继续”，承接 08 本地替身实现、验证、两轴预检和提交。
- 干净起点：`de9e71b5474007db49094c2b0a26d1bd3077118b`；认领 `9584383`。
- 固定实现：`05938a9c119e4e63dde01ab79a61731efcfc2934`；最终测试候选：`20b7358e34820a27714f272f20cd88a78daaae27`。
- 两提交仅相差三个浏览器按钮选择器及 preflight-08.md；应用、后端测试、迁移、依赖与构建输入的 Git 内容完全一致，Python／升级结果据此复用，不把未重跑项目冒充重跑。
- 本记录属于实现者验证和两轴只读预检，不是项目独立验收、完整 PRD、实际模型、真实业务来源或目标机验收。
- 结论：任务 08 本地替身通路、最终浏览器回归及同内容后端／升级验证通过；首次失败与修正范围均保留。
- 操作与限制：[固定分析的解释与追问](../../docs/ai-explanations.md)；预检：[preflight-08.md](preflight-08.md)。

## 固定对象与全新环境

Windows PowerShell，Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。无新增依赖。规则仍为 recommendations-v2，兼容 selection-input-v1／v2、SIM-MAP-v1；新增迁移 0007 和 ai-summary-v1，不改计算公式。

| 候选文件 | 两固定提交相同的 Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `6a550f1cd1d58ef169a0e004df08b918362cc99b` |
| frontend/src/api-schema.d.ts | `505428aa62e727868b133cbd66f87c3be867284e` |
| migrations/versions/0007_ai_requests.py | `0d62ecfa7530ef513d911656755e05b4865121af` |
| selection_agent/ai_summary.py | `0f950188f4e865ae73fe3cc5285952931c1affd2` |

分别 git archive 到原先不存在的 `runtime/clean08-05938a9`、`runtime/clean08-20b7358`，均新建 .venv 和 node_modules；未复制开发依赖、dist 或现有业务库。Python 按原哈希锁／only-binary 安装；npm ci 按原锁、offline／ignore-scripts／no-audit 安装 129 包，使用已有项目缓存。浏览器使用项目 runtime/ms-playwright；不改全局配置。

| 检查 | 结果与对应固定对象 |
| --- | --- |
| Python 哈希锁安装／pip check | 两全新目录通过；No broken requirements found |
| api:check／typecheck／build | 两全新目录通过；JS 1,141.70kB／gzip 361.96kB |
| export-openapi --check | 两全新目录通过 |
| python -m pytest -s | `05938a9` 全新目录 **158 passed**，487.29 秒；原 128 项＋本卡 30 项；最终提交相关文件无变化 |
| npm run test:e2e | 最终 `20b7358` 全新目录 **12 passed**，1.6 分钟；原 10 项＋本卡 2 项；延期案例 11.2 秒 |
| 0006 → 0007／重复迁移 | `05938a9` 全新目录两套旧模拟库通过；原 17 表旧列／行及 18 份原件不变，外键检查通过；升级后原分析本地解释通过，最终迁移／后端无变化 |

## 可检查行为

自动化只使用明确模拟输入、账号和费用；Python 禁止外部连接，浏览器每个夹具只放行所属回环源。实际子进程也只调用本仓库本地替身，没有网络模型客户端或凭据入口。

| 范围 | 实际结果 |
| --- | --- |
| 发送白名单 | 服务端按选择投影显示编号、原文标题、市场、窗口、归一化收入／费用、结果风险及来源性质／复核状态；RecordingDouble 接收正文与 sent_body 完全相同，正文不含卖家、来源凭证、原件引用、账号、内部 UUID 或原始字段 |
| 禁止内容 | 问题、标题及选中历史入队／执行前检查；8 类禁止文本拒绝且不保存请求，短卖家 A1 在问题／标题拒绝，a10 可通过；后来新增已知身份也阻止历史再次发送；无效／可识别敏感回答不保存 |
| 上下文与历史 | 对话按用途和完成分析隔离；显式至多 5 商品、3 条成功历史，24,000 UTF-8 字节上限，超额拒绝不静默截断；商品／窗口／指标编号稳定，历史带实际引用的固定事实，来源复核版本不混淆 |
| 指令与证据 | 含指令标题只进入数据字段，替身没有工具／业务写入接口；未知引用、结构错误、结构化值矛盾分别失败，固定利润 492.00 和业务结果不变；不声称自由文本幻觉全部可检测 |
| 全局队列 | 操作系统锁覆盖发送，数据库部分唯一索引约束 running；竞争 worker 不领取第二请求，FIFO 开始时刻晚于前次结束，排队／执行分开；业务 worker 在 AI 持有请求时仍完成分析 |
| 故障与重试 | timeout／rate_limit／auth／network／empty／conflict 本地故障均有可见失败码；超时回归使用 0.1 秒，默认期限 60 秒且拒绝大于 60；手动重试新增编号并关联旧失败，旧失败／映射／业务结果保持，重复同键只有一项、改参数 409 |
| 实际进程恢复 | 启动实际 ai-worker 并等待 running／已尝试正文，竞争进程不重领，终止原进程后 Web lifespan 标为 AI_INTERRUPTED；新进程完成原排队第二项，第一项不自动重发；浏览器另重启实际 Web 验证失败历史与手动关联重试 |
| 默认关闭与权限 | disabled 立即保存 AI_NOT_CONFIGURED，sent_body／answer 为空且不标模拟成功；AI 全不可用时来源复核、提交和主管采纳继续通过；角色／用途／Origin／CSRF 约束生效，跨分析历史拒绝 |
| 双语界面 | 新回答随当前语言，旧中文问答保留原文；商品标题原文，替身标识显著，展示失败历史、队列／执行时长、模型／提示词／正文和仅本地映射 |

## 迁移与历史保护

旧库来自任务 07 固定模拟运行目录 `runtime/clean07-8e49f32/runtime/upgrade-check/{legacy-v1,ordinary-v2}`。先只读确认 0006、全部规范记录 nature=simulated，使用 SQLite backup 生成独立副本；不迁移源库。升级到 0007 后重复 migrate，逐表按旧列比较全部行，核对外键、原件 SHA-256 及源数据库哈希。

legacy-v1 保留 5 份原件；ordinary-v2 保留 13 份原件及 1 条已采纳决定。升级副本登录、对原有基础完成分析发问、实际 ai-worker --once 生成模拟回答后，除正常增加会话与命令回执，全部旧业务表、父分析、情景记录和旧决定均不变。未提前用情景分析开展 09 的联合验收。

## 失败、截图与运行证据

首轮固定实现的全套浏览器为 11 通过、1 超时；同提交带 trace 的延期案例复查再次超时。预览 HTTP 已成功（约 31ms），后次按钮完整名称匹配被加载图标前缀影响。三个选择器改为匹配业务文案末尾后，相同业务断言 11 秒内通过；不加超时、不跳断言、不改变应用代码。该修正单独固定为 `20b7358`，首次失败记录保留。

原始日志／诊断：`runtime/clean08-05938a9/runtime-{pytest,browser,browser-scenario-recheck,browser-scenario-diagnostic,upgrade-check}.log` 及 `runtime-upgrade-results.json`。最终前端检查、构建和完整浏览器日志：`runtime/clean08-20b7358/runtime-*.log`。升级验证脚本副本为初次全新目录的 `runtime-upgrade-check.py`，只操作独立模拟副本。

截图位于最终目录 `runtime/screenshots/task08-ai.png`、`task08-ai-recovery.png`；开发与最终全新目录截图均逐张检查，模拟标识、原历史、失败和关联重试可见。运行数据库、原件、截图及依赖均在忽略目录，不入 Git。

| 运行证据 | SHA-256 |
| --- | --- |
| clean08-05938a9/runtime-pytest.log | `164e760c4ffdaac1d1fd3ba8a67a76b4195be9c433e04a99d694f88c3296ba43` |
| clean08-05938a9/runtime-upgrade-results.json | `118e98c3dfc21d80d00c2874a958a009cbbf72c5b8a91d39919f15771cfc970b` |
| clean08-20b7358/runtime-browser.log | `62bf77152c83c520fe5fbe4eb81904be47ee48c48847058924effd9bccce0653` |

## 未验证项与下一项

本卡仅证明固定摘要、队列、故障和手动恢复的本地替身通路。未验证实际模型服务／账号权益／解释质量／真实网络连接读取期限、真实业务来源或真实摘要外发、服务器／HTTPS／资源与完整备份恢复。过滤已知身份及常见模式不保证识别所有自由文本隐私或幻觉，不构成外发授权。

仍保留 Vite 单包体积提示和 Starlette TestClient 弃用提示；安全回归中外部连接被 pytest-socket 阻止并产生预期告警。下一项为 **09：本地综合验收与双语**，含延期情景与 AI 失效联合验证；本卡通过不自动授权 09 或外部操作。
