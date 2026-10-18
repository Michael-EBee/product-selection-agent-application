# 任务 05 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：用户在 04 完成后要求“继续”，承接 05 本地模拟实现、验证、两轴预检和提交。
- 干净起点：`bce5792c5a66692e17143b5d1090a64a3fab6a46`；认领提交 `45e3b10`。
- 固定实现候选：`2a25930e236474d9c394288f0e98edda540caf2f`；业务实现 `fed11386123fe5a0697d7474b4d9412030a507f0`，后续仅调整浏览器定位及预检记录。
- 结论：任务 05 本地实现与全新目录复现通过；这是实现者验证及两轴只读预检，不是项目独立验收、完整 PRD、真实来源或目标机验收。
- 业务约定：[source-review-decisions.md](../../docs/source-review-decisions.md)；预检：[preflight-05.md](preflight-05.md)。

## 固定对象与全新环境

Windows PowerShell，Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。没有新增依赖；分析规则仍为 recommendations-v2，输入兼容 selection-input-v1／v2。迁移新增 0004，不重建旧表、不修改旧输入或分析 JSON。

| 候选文件 | Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `7a0cc9cd67ef5cc7fb1cbfd46b64f4179f4c699f` |
| frontend/src/api-schema.d.ts | `61695c6e0db32aed23828476ffa75c29a290b7f4` |
| templates/selection-v1/simulated.xlsx | `ab25156afb27bc7d7a84510d8e13c9145df2f825` |
| migrations/versions/0004_reviews_and_decisions.py | `a0a9fda5d2371384c8dd50abbc811ab6fa4cafe2` |

模拟 XLSX SHA-256：`697b9fe575b5e862bf1846f72f7194580a2c3dea07e159f880354e32353505c2`。原模板／映射版本未更新，所有新增测试证据文本均明确 SIMULATED。

用 git archive 固定候选，Expand-Archive 解压到原先不存在的 `runtime/clean05-2a25930`。新建 .venv／node_modules，没有复制开发环境、dist 或数据库；Python 按哈希锁、only-binary 安装，npm ci 使用项目内已有下载缓存、offline／ignore-scripts／no-audit，129 包。浏览器复用项目 runtime/ms-playwright，未更新依赖或全局配置。

Git core.autocrlf=true，归档部分文本为 CRLF；核对表中为 Git blob，规范化换行后锁文件／迁移内容与固定对象相同。OpenAPI 和生成类型按现有属性保留 LF，归档字节与候选相同。

| 检查 | 结果 |
| --- | --- |
| Python 哈希锁安装／npm ci | 通过；全新 .venv／node_modules，前端 129 包 |
| python -m pytest -s | **98 passed**，118.01 秒；原 81 项＋本卡 17 项 |
| export-openapi --check／pip check | 通过；No broken requirements found |
| npm run api:check／typecheck／build | 通过；JS 1,108.21kB／gzip 352.48kB |
| npm run test:e2e | **8 passed**，33.7 秒；原 6 项＋本卡 2 项，真实 Web／worker／Chromium |
| 0003 → 0004 旧模拟库 | 通过；两套库原九表的全部行摘要、13 份私有原件及旧分析保持不变，重复迁移无改写；原 recommendations-v2 分析可复核、提交、采纳，利润 492.00 |

既有 100 SKU／9,000 销量／1,000 库存／800 费用固定负载仍全量发布；CSV／XLSX 业务指纹均为 `8e43c97e2d1da61304c274359e9fd2eb8cdb7c5b6e3549c80f7ba1c7d2983915`，分析提交至全量读完约 1.911／1.896 秒。它是单次本机回归观察，不是目标机吞吐、资源或规定性能验收。

## 业务与并发证据

| 范围 | 实际行为与证据 |
| --- | --- |
| 普通双角色 | 选品人员未复核时不能提交；主管在尚无提交版本追加证据；选品人员提交后由另一实际主管采纳，保留两个真实测试账号及两次原核验引用，30 天利润仍 492.00 |
| 核验历史 | 空白方法／映射等字段 422；选品人员核验 403；事件追加、不覆盖；同原件新版本仍待核验；旧请求重放同时给出原事件和后来冲突的当前状态 |
| 主窗口及所用来源 | 第 8 天计划的另一来源未复核不阻止 7 天现货候选，但阻止采用它的 30 天候选；未完成分析或主窗口零供应阻止提交；30 天有供应可单独提交，负利润不新增禁止门 |
| 权限／用途 | 匿名 401、CSRF 403、错用途 409／404；普通自审禁止且角色后改也禁止；测试所有者同账号自提自审有例外标记，正式范围不具该例外，模拟来源即使已复核也不能正式提交 |
| 正式分支构造测试 | 虚构输入仅将 nature／declaration 声明改为 actual／business 来隔离分支；复核前仍阻止，复核后普通两角色可走通。它不是实际业务数据或真实核验 |
| 唯一／重审 | 同分析／SKU 跨窗口只有一个待审；同键异输入 409；重复请求不追加事件；本人撤回后显式关联新提交，终结记录不覆盖 |
| 后来冲突与新版本 | 新上传不更换原依据；历史采纳保持原状态、利润及原已复核引用，当前冲突另列，并阻止受影响新提交／决定；可重新考虑关联前次终结记录 |
| 冲突／决定竞争 | 两独立 app／数据库连接，真实 BEGIN IMMEDIATE 和写 SQL 暂停点控制先后；竞争连接的第一条且等待期间唯一 SQL 是 BEGIN IMMEDIATE，保护读取没有提前发生。冲突先获锁则决定未执行；决定先获锁则先合法采纳，后来冲突仍保留 |
| 撤回／决定竞争 | 两种先后顺序均只产生一次终结事件，后到者返回 submission_not_pending 及当前对象，不把未执行报告成功 |
| 锁失败与原子性 | 独立连接持锁超时返回 503 storage_busy，没有候选／回执半成品；释放后同键成功。事件、引用、状态、回执一起提交，回滚不改变旧视图 |
| 数据库完整性 | 独立连接外键开启；跨用途复核 FK 拒绝，同分析／SKU 双待审 UNIQUE 拒绝，追加事件和终结提交覆盖被触发器拒绝 |
| 浏览器与双语 | 两普通会话导入、分析、核验、提交、决定、后来冲突并展开原事件；切换中英文保留理由。双来源切换清空八字段、状态及反馈，并显示明确范围；请求期间禁用切换 |

并发协调用 SQLAlchemy before_cursor_execute 观察真实 SQLite 语句及线程事件，不用假的数据库或以睡眠猜测顺序。两个独立连接按真实写锁序列化；本机结果不等于服务器两用户吞吐或资源验收。

## 迁移与失败记录

前候选 fed1138 的全新目录完整 Python 为 98 passed／164.25 秒；浏览器 6 passed／2 failed，加载按钮图标影响精确名称定位。中间候选 ff932dc 增长等待仍为 7 passed／1 failed，排除了“只需更多时间”的判断；诊断实际按钮可见、启用，文字后缀定位后 7.6 秒通过。失败日志分别保留于 runtime/clean05-fed1138／clean05-ff932dc，未当作通过；最终候选统一修正两处定位并恢复默认时限，重新完整验证。

两轴预检修复 1 项 Standards P3（无用返回字段）和 1 项 Spec P2（来源切换草稿误用）；最终均为 0。开发时还修复复核重放缺少当前来源投影；没有删除失败证据或跳过检查。

最终完整输出与本机截图保留在 `runtime/clean05-2a25930`：Python 输出 runtime-python-checks.txt，浏览器输出 runtime-browser-checks.txt；[决定后发现冲突并保留原核验](../../runtime/clean05-2a25930/runtime/screenshots/task05-decision-conflict.png)。迁移探针 runtime-upgrade-check.py／runtime-upgrade-results.json 使用 task04 归档下明确模拟库的只读 SQLite backup，仅在新目录副本运行迁移、重复迁移和业务命令；41／165 条原输入、旧 existing-product-v1／recommendations-v2 结果、账号和会话均逐表摘要一致，原库未修改。

本卡覆盖 AC11、AC12、AC16 及相关用途、固定历史和可计算条件的本地部分。完整队列／100–101 分批／心跳及重试恢复属 06，延期情景属 07，模型替身及联合验收属 08／09。真实来源、税费／汇率、预测效果、实际 glm-4.7-flash、Ubuntu／补丁、阿里云上海 2 核 2GB、HTTPS、内存／OOM／并发及完整备份恢复仍未验证；没有真实数据外发、模型调用或服务器操作。

保留 TestClient 弃用、NO_COLOR 和前端单包告警；不据此宣称无漏洞。最终证据提交只更新本记录、任务和计划，应用／锁／测试仍对应固定候选。
