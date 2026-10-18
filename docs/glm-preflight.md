# glm-4.7-flash 调用前检查

本页对应任务 10 的**本地准备部分**。2026-10-18 用户明确选择“尚未配置，先完成本地适配和调用前检查”。本轮没有实际模型请求、实际凭据读取、账号控制台操作或真实业务摘要外发；真实可达性、权益、延迟及解释质量全部未验证。

## 当前通路

- 默认 `SELECTION_AI_MODE=disabled`；本地演示仍用 `stub`。`glm` 固定为中国智谱标准 API 的 `glm-4.7-flash`，不接受自定义模型或端点，不回退到其他模型。
- 真实发送还需要 **AI worker 进程**同时设置 `SELECTION_AI_ALLOW_SEND=synthetic-only` 和非空 `SELECTION_AI_API_KEY`。缺一即 `AI_NOT_CONFIGURED`，不记录已尝试发送的正文；Web 进程不需要密钥。本轮没有开启这个开关。
- `glm` 仅接受测试用途，且同一输入版本的所有来源声明、每行性质和字段性质覆盖都必须为 `simulated`。正式用途、实际记录及混合性质版本均被拒绝。性质标记是输入声明，不能自动证明内容无隐私；未来真实数据发送仍须另定范围。
- 入队时固定提供者和模型。worker 模式改变后，旧队列不会被重新路由到另一提供者；请检查失败状态，再明确手动重试。
- 每次只有一个已开始请求，无自动重发。连接、读取及完整执行均在至多 60 秒总期限内，排队另计；响应上限 256 KiB。非流式、关闭思考、JSON 对象输出、最多 2048 输出 token，无工具、搜索或业务写入。
- 发送审计保存准确 HTTP JSON 正文（模型、完整 system/user messages 和参数），不含鉴权头。没有发送时保存计划摘要；已尝试不证明供应商接收。旧替身审计保持原格式和内容。
- 结构化数值和引用继续按固定事实严格核对。原始响应、供应商错误消息、鉴权头和密钥不入日志／记录；错误只保存本地分类。自由文本解释质量仍须实测，不能由 JSON 解析通过推定。

## 无网络预检

```powershell
.\.venv\Scripts\python.exe -m selection_agent.cli ai-preflight
```

此命令不访问数据库或网络，不读取／打印密钥值，只检查凭据变量**是否存在**，不检查其是否非空或有效。输出恒有 `will_send:false`、`actual_requests_made:0`、`supplier_access_verified:false`，不是服务连通测试。默认配置不会调用模型；不要为了预检先开启发送。

## 官方公开资料核对（2026-10-18）

| 项目 | 当前公开资料及本地选择 | 仍需确认 |
| --- | --- | --- |
| 模型／端点 | `glm-4.7-flash`；`POST https://open.bigmodel.cn/api/paas/v4/chat/completions`，Bearer 认证 | 该账号是否可访问、目标网络可达性 |
| 请求参数 | 显式 `stream:false`、`thinking:{"type":"disabled"}`、`response_format:{"type":"json_object"}`；提示词明确 JSON 字段，应用再验证 | 该组合的实际响应及 JSON 稳定性 |
| 输出预算 | 模型页列最大输出 128K，接口上限 131072；本项目主动限制为 2048，截断按无效响应处理 | 不把示例参数当默认值，实际 token／质量另记录 |
| 价格 | 当前官方表列 Flash 输入／输出免费 | 不等于永久、无限量或账号已有权限；调用前核对账号及标准 Key 的适用计费规则 |
| 并发 | 官方要求在控制台查看模型额度，可能动态限流；本项目主动串行 | 不凭公开旧信息宣称该账号固定并发数 |
| 错误 | 401／403 分类鉴权；429 的 1302 分类限流、1113／1308 分类账号额度／计费不足；其余服务错误保留通路失败 | 实际账号错误及供应商条件未测，不故意制造限流 |
| Key 类型 | 官方 2026-10-16 公告区分标准 API 与 Coding Plan Key | 不假定编程套餐 Key 可调用标准端点；控制台检查权限和权益 |

一手依据：[模型](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash.md)、[HTTP 调用](https://docs.bigmodel.cn/cn/guide/develop/http/introduction.md)、[接口参数](https://docs.bigmodel.cn/api-reference/模型-api/对话补全.md)、[思考模式](https://docs.bigmodel.cn/cn/guide/capabilities/thinking-mode.md)、[结构化输出](https://docs.bigmodel.cn/cn/guide/capabilities/struct-output.md)、[定价](https://docs.bigmodel.cn/cn/guide/start/pricing.md)、[速率限制](https://docs.bigmodel.cn/cn/api/rate-limit.md)、[错误码](https://docs.bigmodel.cn/cn/api/api-code.md)、[用户权益](https://docs.bigmodel.cn/cn/guide/platform/equity-explain.md)、[Key 分类](https://docs.bigmodel.cn/cn/coding-plan/notice/api-key-management.md)。网页为可变资料，真正调用前应重新核对账号条件。

## 实际调用前仍需的输入

1. 用户明确实际调用范围：官方标准端点、本机环境、仅冻结模拟摘要、允许的请求数量及费用边界。建议先一次最小请求，再按下面矩阵串行验证；此建议尚未授权执行。
2. 在自己的智谱控制台确认标准 API Key、Flash 权限、账号权益、并发／用量和计费规则。只报告非敏感结论，不发送控制台凭据或含密钥截图。
3. 由用户在 AI worker 专用 PowerShell 安全设置凭据；不要把 Key 粘贴到聊天、命令行参数、`.env.example` 或 Git 文件。程序不会自动加载 `.env`。
4. 停止本机 Web／业务 worker／AI worker 写入后先备份，再执行 `python -m selection_agent.cli migrate`。0008 只扩展 AI 提供者约束，保留请求、重试关系和业务表。不要对正在服务的数据库执行迁移。

以下仅供未来获准调用时人工操作，**本轮不执行**：Web 只设置 `SELECTION_AI_MODE=glm`；AI worker 使用同一隔离目录和模式，在交互式终端通过不回显输入配置密钥，再显式开启仅模拟发送。示意：

```powershell
# 仅在实际调用范围获准、账号条件确认后，在 AI worker 专用终端执行。
$taskSecret = Read-Host 'Standard API key (hidden)' -AsSecureString
try {
    $env:SELECTION_AI_API_KEY = [System.Net.NetworkCredential]::new('', $taskSecret).Password
    $env:SELECTION_AI_MODE = 'glm'
    $env:SELECTION_AI_ALLOW_SEND = 'synthetic-only'
    .\.venv\Scripts\python.exe -m selection_agent.cli ai-worker --once
} finally {
    Remove-Item Env:\SELECTION_AI_API_KEY -ErrorAction SilentlyContinue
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
