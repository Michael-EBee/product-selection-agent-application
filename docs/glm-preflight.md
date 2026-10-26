# glm-4.7-flash 调用前检查

**最新服务结果（2026-10-26）：修订 v2 的 M01 连续三次 HTTP 429／业务码 1305（平台过载），已按上限停止。** 其余六例未发，没有得到模型回答，七例 v2 质量仍未验证；v2 新增三次、加此前 v1 两次，本次续作五次，累计十次。旧史、业务数据、固定报文和既有私密配置保持；不会在单例失败停止后使用余量。[收据与限制](../.scratch/selection-agent/matrix-execution-10.md#修订矩阵-v2-实际结果与服务停止)已保留，完整模型验收未完成。

**此前 v1 质量结果（2026-10-26）：M01 质量失败后按约定停止。** 两次实际请求分别为 429／1305 和 200／stop；后者 58.625 秒，应用结构及显式声明正确，但未覆盖固定标准要求的售出 58 件。已保存质量失败，没有发送 M02–M07 或使用余量；当时本轮 2、累计 7，旧史及业务数据保持。[执行结果](../.scratch/selection-agent/matrix-execution-10.md)与[修订问句 v2](../.scratch/selection-agent/matrix-10-v2.md)分别留存；最小连通获证不代表完整模型矩阵通过。

**此前最小本机结果（2026-10-22）：私密配置及最小模拟调用已验证可用。** 用户批准同一冻结正文最多 3 次的有界验证后，第 1 次 HTTP 429／1305（平台过载），等满 30 秒后第 2 次 HTTP 200／finish_reason=stop，8.656 秒，非空 JSON 解释通过应用结构、引用及 8 条显式事实声明校验；用量 1292／678／1970 Tokens。成功后已停止，第 3 次未准备／发送；本轮 2 次、累计 5 次，旧失败、业务快照与准确报文审计保持，队列空。仍仅是本机、单个纯模拟样例的结果，完整模型矩阵、持续可用性、账号其他额度及目标服务器环境未验证，见[本次安全收据与限制](../.scratch/selection-agent/preflight-10.md#有界验证实际结果与停止)。

本页保留任务 10 的**历史本地准备及后续调用记录**。2026-10-18 用户明确选择“尚未配置，先完成本地适配和调用前检查”。当时没有实际模型请求、实际凭据读取、账号控制台操作或真实业务摘要外发；真实可达性、权益、延迟及解释质量全部未验证。

2026-10-24 已继续准备[七个固定模拟场景及预期](../.scratch/selection-agent/matrix-10.md)，涵盖中英、追问、利润分项、晚到货、缺费用、跨市场待验证及周变化／缺日；全部仅本地准备，新真实调用 0、累计仍 5。上次范围已经结束，新矩阵及至多九次总量的维护提案待用户选择；不会复用余量或自动发送。

2026-10-21 按用户提供的模型接入规范更新本页和本地适配。用户所引资料核实日期为 2026-10-20，本次公开资料复核日期为 2026-10-21；项目账号权限与限额仍未实测。本次只涉及模型接入，不改变其他项目需求或实际服务调用授权。

同日后续：用户批准冻结单次请求并授权私密配置。现已通过本机隐藏输入保存 DPAPI 密文，仅向单次 worker 注入环境；**1 次实际尝试返回 `AI_AUTH_FAILED`（401／403 分类），未重试、未生成回答**。配置完成不表示账号已通过鉴权，账号标准 Key 有效性与权限仍待确认。详细指纹及结果见[任务 10 记录](../.scratch/selection-agent/preflight-10.md)。

2026-10-22 后续：用户确认标准 API 来源并通过可见的不回显窗口更正保存值，单份 DPAPI 密文读回一致。再经明确批准，向同一端点追加 **1 次**相同冻结正文：**HTTP 200／AI_EMPTY_RESPONSE**，55.272 秒，无有效回答、无自动重试；供应商报告用量为 prompt 1088／completion 812／total 1900 Tokens。本次证明更正后的凭据能完成这次官方请求，解释文本验收仍失败。累计两次实际尝试保留，队列无待发；账号持续可用性、额度／频率及完整矩阵未验证。原鉴权失败与业务数据均保持，见[本次完整结果](../.scratch/selection-agent/preflight-10.md#2026-10-22-获准追加一次的实际结果)。

本地排障后，新建 glm 请求采用 `selection-explanation-glm-v2`：system 消息提供 AiAnswer 的 JSON Schema，明确 `text` 为请求语言的非空白字符串、`claims` 为完整证据值数组、`citations` 为至少一条已给定 ID；HTTP 继续使用 `response_format={"type":"json_object"}`，程序端继续验真。该字段的官方说明是 JSON 格式输出，项目字段契约由提示词与本地校验共同约束，见[接口定义](https://docs.bigmodel.cn/api-reference/%E6%A8%A1%E5%9E%8B-api/%E5%AF%B9%E8%AF%9D%E8%A1%A5%E5%85%A8)。这项本地改进尚未经新实际请求验证。

适配器在每次 send 前重置 `response_diagnostics`；仅记录数值 HTTP 状态、固定枚举 finish_reason（stop／length／tool_calls／other）、answer_kind（unparsed／object／array／null／scalar）与 text_state（uninspected／not_applicable／missing／null／not_string／blank／nonblank）。本地单次维护入口可将这些值加入安全收据；不加入公共 API 或业务表，不复制响应、思考文本、未知字段名、供应商错误消息或凭据。没有诊断的旧收据保持原样，不能据新增能力补造历史形状。

v2 单次验证的[冻结正文](../.scratch/selection-agent/model-request-10-v2.json)只改变 system 内容，其余模型、参数和纯模拟摘要保持；5410 字节，SHA-256 `137f976fad0fe73288e38dc9a0b6c2ed6b257e918c3ec8487769a299dad8b208`。用户随后确认提交 c0485b013e4f531a6d386a6b2f59138d31045fa4 中该正文的本机 1 次范围，现已执行：**HTTP 429／本地 AI_NETWORK_ERROR**，0.458 秒，无回答及可用用量记录、无自动重试。后备分类不证明断网，v2 格式仍未得到有效模型回答验证；累计三次尝试、队列空，旧失败和业务数据保持。完整收据及限制见[本次记录](../.scratch/selection-agent/preflight-10.md#2026-10-22-v2-获准单次调用结果)。

按[官方错误码](https://docs.bigmodel.cn/cn/api/api-code)，429 包括速率、平台过载、额度等多种业务原因；本次未保留业务码或原始消息，不能确定具体类别。官方[速率限制说明](https://docs.bigmodel.cn/cn/api/rate-limit)给出的[账号速率页面](https://bigmodel.cn/usercenter/proj-mgmt/rate-limits)已在 Chrome 标签清单出现，但读取绑定连续超时，当时助手没有读到具体数值。随后用户报告该模型“并发数限制1”；记录为用户提供的账号条件，其余限制提示及账号全局在途请求仍未知。本项目已按单请求串行执行，不能仅凭上限 1 认定或排除账号级限流，也不能推定为平台过载。

本地诊断现增加 `provider_error_code`：收到 HTTP 429 后先设为 `unknown`，正常解析后只保存官方已知的 429 业务编号；未知／缺失／异常结构保持 `unknown`。非 429／下一次尝试重置为 null；不保存任意返回码或错误原文，也不改变已有失败分类。未来安全收据可区分例如 1302 账号速率、1305 平台过载、1113／1308 额度条件；历史 429 收据没有该字段，不能补造。请求正文、模型参数、禁发默认和无自动重试均保持，后续真实请求仍须具体范围，不切换收费模型。

## 用途和服务边界

本项目模型调用严格限定为**非商业个人研究、学习和开发测试**，并遵守平台现行用户协议及其他使用限制。该项目自限用途不表示已经取得无条件的实际业务决策或商业服务许可，也不把公开文档当成项目账号授权证据。

统一使用智谱 BigModel 国内开放平台的 `glm-4.7-flash` 免费推理 API，Key 类型为**模型标准 API**，不使用个人或团队 Coding Plan Key。真实密钥仅由服务器环境变量 `ZAI_API_KEY` 注入，不硬编码、提交或打印；不再读取旧的 `SELECTION_AI_API_KEY`，也不做凭据回退。

SDK Base URL 为 `https://open.bigmodel.cn/api/paas/v4/`；当前实现继续用已锁定的 HTTP 客户端访问下述固定 POST 接口，不新增 SDK 依赖。不得自动切换收费的 `glm-4.7-flashx` 或其他模型。搜索、Embedding、文档解析等附加服务不属于免费推理承诺；免费、权限、频率和额度以账号及现行平台规则为准。

## 当前通路

- 默认 `SELECTION_AI_MODE=disabled`；本地演示仍用 `stub`。`glm` 固定为中国智谱标准 API 的 `glm-4.7-flash`，不接受自定义模型或端点，不回退到其他模型。
- 真实发送还需要 **AI worker 进程**同时设置 `SELECTION_AI_ALLOW_SEND=synthetic-only` 和非空 `ZAI_API_KEY`。缺一即 `AI_NOT_CONFIGURED`，不记录已尝试发送的正文；Web 进程不需要密钥。下述单次入口仅为获准 worker 设置开关，不作持久化。
- `glm` 仅接受测试用途，且同一输入版本的所有来源声明、每行性质和字段性质覆盖都必须为 `simulated`。正式用途、实际记录及混合性质版本均被拒绝。性质标记是输入声明，不能自动证明内容无隐私；未来真实数据发送仍须另定范围。
- 入队时固定提供者和模型。worker 模式改变后，旧队列不会被重新路由到另一提供者；请检查失败状态，再明确手动重试。
- 每次只有一个已开始请求，无自动重发。HTTP 客户端初始超时为 **120 秒**，项目现行 PRD 的完整执行期限仍为**最多 60 秒**，排队另计，外层期限可先取消请求。这两个配置层次分开，未把本次客户端建议扩展为 PRD 等待目标变更。响应上限 256 KiB。
- 当前初始请求为 `stream:false`、`max_tokens:4096`、`temperature:0.2`、`thinking:{"type":"disabled"}`，不同时设置 `top_p`。当前解释需要 JSON，故添加 `response_format:{"type":"json_object"}` 并继续程序端结构／事实校验；无工具、搜索或业务写入。4096、0.2 和 120 秒是项目初始配置，不是模型固定限制。
- 发送审计保存准确 HTTP JSON 正文（模型、完整 system/user messages 和参数），不含鉴权头。没有发送时保存计划摘要；已尝试不证明供应商接收。旧替身审计保持原格式和内容。
- 结构化数值和引用继续按固定事实严格核对。原始响应、供应商错误消息、鉴权头和密钥不入日志／记录；错误只保存本地分类。自由文本解释质量仍须实测，不能由 JSON 解析通过推定。

## 返回协议与条件能力

普通回答读取 `choices[0].message.content`；当前通路要求其中为可验证的 JSON。`finish_reason=stop` 才按正常完成处理，`length` 为截断，不作完整回答；`tool_calls` 代表需要工具执行，但本项目未启用工具，当前会拒绝这类响应，不自行执行操作。

用量从 `usage` 读取；适配器仅在当前实例保留 `prompt_tokens`、`completion_tokens`、`total_tokens` 三项非负整数，缺失或无效时为未知，下一次尝试前清空，不推定零费用。该诊断暂不写入业务回答、历史表或页面，不保存供应商其他诊断字段。

模型支持文本输入／输出，文档列上下文 200K Tokens、最大输出 128K Tokens。历史、系统消息、未来可能的工具信息及生成内容都占预算，不能将两项上限相加。本项目另有 24,000 UTF-8 字节的白名单请求预算，字节预算不等同于 token 限额。

以下是未来另行启用能力时的接入约定，本轮不新增这些功能：需要思考时显式设 `thinking:{"type":"enabled"}`；流式读取 `delta.content`，思考内容读取 `delta.reasoning_content`。若使用 `clear_thinking:false`，按官方要求完整回传历史思考内容。Function Calling 通过 `tools` 定义函数，当前文档的 `tool_choice` 仅支持 `"auto"`；程序须解析、校验和执行工具，再以 `role:"tool"`、对应 `tool_call_id` 及结果回传。

首次连通性验证及当前队列的自动重试均保持关闭。将来若启用有上限的退避重试，仅适用于限流、平台过载及暂时性服务错误；鉴权、参数、上下文超限和欠费先排查，不自动反复请求，也不切换收费模型。当前手动重试保留原失败，并创建新关联记录。

## 无网络预检

```powershell
.\.venv\Scripts\python.exe -m selection_agent.cli ai-preflight
```

此命令不访问数据库或网络，不读取／打印密钥值，只检查凭据变量**是否存在**，不检查其是否非空或有效。输出恒有 `will_send:false`、`actual_requests_made:0`、`supplier_access_verified:false`，不是服务连通测试。默认配置不会调用模型；不要为了预检先开启发送。

## 官方公开资料核对（2026-10-21）

| 项目 | 当前公开资料及本地选择 | 仍需确认 |
| --- | --- | --- |
| 模型／端点 | `glm-4.7-flash`；`POST https://open.bigmodel.cn/api/paas/v4/chat/completions`，`Authorization: Bearer <API_KEY>` 及 `Content-Type: application/json` | 该账号是否可访问、目标网络可达性 |
| 请求参数 | 必填 `model`／`messages`；初始 4096 输出 token、温度 0.2、关闭思考与流式，不同时调 `top_p`；JSON 模式仍需应用校验 | 用户给定的初始配置不是供应商默认值或固定限制；实际组合未测 |
| 输出预算 | 模型页列 200K 上下文、最大输出 128K；当前 4096 输出预算，截断按无效响应处理 | 历史／工具／生成内容共同计入上下文，不把上限相加 |
| 价格 | 当前官方表列 Flash 输入／输出免费 | 不等于永久、无限量或账号已有权限；调用前核对账号及标准 Key 的适用计费规则 |
| 并发 | 官方要求在控制台查看模型额度，可能动态限流；本项目主动串行 | 不凭公开旧信息宣称该账号固定并发数 |
| 错误 | 401／403 分类鉴权；429 的 1302 分类限流、1113／1308 分类账号额度／计费不足；其余服务错误保留通路失败 | 实际账号错误及供应商条件未测，不故意制造限流 |
| Key 类型 | 使用模型标准 API Key，服务器 `ZAI_API_KEY`；不使用 Coding Plan Key | 控制台确认 Key 类型、权限和权益 |

一手依据：[模型](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash)、[HTTP 调用](https://docs.bigmodel.cn/cn/guide/develop/http/introduction)、[接口参数](https://docs.bigmodel.cn/api-reference/模型-api/对话补全)、[思考模式](https://docs.bigmodel.cn/cn/guide/capabilities/thinking-mode)、[结构化输出](https://docs.bigmodel.cn/cn/guide/capabilities/struct-output)、[定价](https://docs.bigmodel.cn/cn/guide/start/pricing)、[用户协议](https://docs.bigmodel.cn/cn/terms/user-agreement)、[速率限制](https://docs.bigmodel.cn/cn/api/rate-limit)、[错误码](https://docs.bigmodel.cn/cn/api/api-code)、[用户权益](https://docs.bigmodel.cn/cn/guide/platform/equity-explain)、[Key 分类](https://docs.bigmodel.cn/cn/coding-plan/notice/api-key-management)。网页为可变资料，真正调用前应重新核对账号条件。

## 实际调用前仍需的输入

1. 用户明确实际调用范围：官方标准端点、本机环境、仅冻结模拟摘要、允许的请求数量及费用边界。原单次、凭据更正后的单次及 v2 正文单次现均已使用；更多请求和下面矩阵仍需明确范围，不能由单次批准推定全部获准。
2. 在自己的智谱控制台确认标准 API Key、Flash 权限、账号权益、并发／用量和计费规则。只报告非敏感结论，不发送控制台凭据或含密钥截图。
3. 由用户在 AI worker 专用 PowerShell 安全设置凭据；不要把 Key 粘贴到聊天、命令行参数、`.env.example` 或 Git 文件。程序不会自动加载 `.env`。
4. 停止本机 Web／业务 worker／AI worker 写入后先备份，再执行 `python -m selection_agent.cli migrate`。0008 只扩展 AI 提供者约束，保留请求、重试关系和业务表。不要对正在服务的数据库执行迁移。

以下仅供未来获准调用时人工操作，**本轮不执行**：Web 只设置 `SELECTION_AI_MODE=glm`；AI worker 使用同一隔离目录和模式，在交互式终端通过不回显输入配置密钥，再显式开启仅模拟发送。示意：

```powershell
# 仅在实际调用范围获准、账号条件确认后，在 AI worker 专用终端执行。
$taskSecret = Read-Host 'Standard API key (hidden)' -AsSecureString
try {
    $env:ZAI_API_KEY = [System.Net.NetworkCredential]::new('', $taskSecret).Password
    $env:SELECTION_AI_MODE = 'glm'
    $env:SELECTION_AI_ALLOW_SEND = 'synthetic-only'
    .\.venv\Scripts\python.exe -m selection_agent.cli ai-worker --once
} finally {
    Remove-Item Env:\ZAI_API_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:\SELECTION_AI_ALLOW_SEND -ErrorAction SilentlyContinue
    $taskSecret.Dispose()
}
```

环境变量只交给 worker；运行期间仍存在其进程内存中。不要输出环境或开启会打印请求头的调试器。`--once` 最多领取一个请求，但须事先核对该隔离数据库的队列，只保留获准的模拟请求。

## 固定实际服务验证矩阵（尚未执行）

使用 [冻结模拟原件](../templates/acceptance-v1/README.md)，保留版本指纹、评估日及固定分析。按相同案例分别产生中文和英文新回答，追问只选同一分析的必要历史；每次在审计面板核对发送内容，记录开始时间／耗时／状态，核对来源与数值引用。

| 案例 | 操作及独立预期 | 实际结果 |
| --- | --- | --- |
| 利润分项 | hand-calculated 的 A／B，费用主题；逐项与已冻结手算值一致，不增加费用事实 | 未调用 |
| 晚到货 | joint-flow 的 0001，SIM-PLAN-1 延至 11-09 到仓、11-10 可售并复核仓储；子分析销量 89/3、利润 237 AUD，保持父分析 330 AUD | 未调用 |
| 数据不足 | 创建明确缺少历史／供应日期的模拟输入；解释固定暂缓或缺口，不补造数值 | 未调用 |
| 跨市场待验证 | joint-flow 的 0002，系数 0.5、预计可售第 8 天；7 天暂缓、30 天销量 46／利润 384 AUD，明确未经目标市场经营验证 | 未调用 |
| 周变化 | hand-calculated 完整／不足周参考，以固定分析已发布的 recent_week／previous_week／change_reason 为准，不把历史变化当未来精度 | 未调用 |

实际服务失败不得删记录或改成替身成功。保留模型响应质量不足结论；故障注入与供应商实测分开标记。现有本地检查补充超时、额度、限流、网络和重试，但不计作供应商发生过这些错误。

本地准备及检查结果见 [任务 10 记录](../.scratch/selection-agent/preflight-10.md)。本卡不会替代任务 11 真实来源、任务 12 目标机或任务 13 预测回测。

## Windows 本机隐藏输入与加密配置（2026-10-21）

用户已批准提交 `5be2fbc6abd0e93e60a75893b27fb40491e9e255` 中冻结的本机 **1 次**模拟请求，并要求代办配置、本人不查看密钥，将一份保存到 `E:\Confidential\api_key`。上面的通用手动示例仍是接口说明；本次具体流程使用以下入口，不要求再次批准同一请求：

```powershell
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File .\tools\glm-credential.ps1 -Action ConfigureAndRun
```

`Bypass` 仅作用于这个脚本进程，不更改系统执行策略。先无密钥核对唯一排队记录、固定业务指纹和准确正文 SHA-256；核对失败即停止。随后本机对话框确认标准 Key、Flash 权限和个人非商业用途，再在 Windows 凭据窗口的 **Password** 栏隐藏输入 Key，Username 保持提示值。不向聊天、命令参数或脚本文件粘贴密钥。

只保存一份 `E:\Confidential\api_key\product-selection-agent\zai-api-key.dpapi`，专用新目录禁用继承，仅授予当前 Windows 账户与 SYSTEM 权限；用户其他文件保持原样，已有项目目录／凭据一律不覆盖。加密采用不额外指定加密 Key 的 Windows DPAPI，绑定当前 Windows 账户；不能作为可直接迁移到其他账户或服务器的明文备份。[微软依据](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/convertfrom-securestring)。

本地程序必须在内存中解密才能调用 API；助手不读取或展示真实密钥内容。`ZAI_API_KEY` 只放入新 worker 的进程环境，不改变父进程／用户／系统环境，不复制到 `.env`。子进程 stdout／stderr 均丢弃，异常不原样回显；配置收据仅保存固定阶段、布尔值和退出码。模型结果仍在原请求记录，由程序验证后保存；`secure-call-result.json` 只含本地请求编号、状态、尝试次数及可用的非负整数 token 用量，不含密钥或供应商原始消息。

[单次维护入口](../tools/glm_first_call.py) 仅针对 `runtime/task10-first-call-bccf1ec0c5d3` 中既定 UUID、业务指纹及 `88d888aa5898667d81368eb42329c5712913e6ad409abd93a3ac1c4f3a596dac` 正文；适配器在发送时再次校验准确 HTTP 字节，同一实例拒绝第二次尝试。其他排队记录、变更正文、已执行记录或非模拟输入均阻止执行。完成／失败均不自动重试，也不更换模型。再次运行配置入口会保留已有凭据并停止；轮换、其他案例和常驻 worker 不在该入口范围内。

无密钥状态检查：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\glm-credential.ps1`。只报告文件是否存在，不读取其内容，也不证明密钥有效。配置、账号确认和实际请求结果须分别留证，不能把对话框确认或加密保存成功当作服务验收完成。
