# 任务 02 实现预检

日期：2026-10-18。固定起点 `be823312f7e50a4464a2db36cfb7f4c58dc37941`；覆盖起点后的提交、暂存／未暂存和全部任务相关未跟踪文件，包括二进制模板。按 implement → code-review 使用两个只读子代理；这是实现预检，不是项目独立验收，也不授权模型、真实业务数据外发或目标机操作。

## Standards

1 组 P3：本次新引入的未使用导入（imports 的 Decimal，evaluation_inputs 的 defaultdict／Decimal，samples 的 json，worker 的 Session，test_imports 的 Path）。均已删除；另清理测试中未使用的 sample_data 导入。未发现凭据泄漏、无关改动或需要强制重构的 smell。

## Spec

4 项已复现并修复：

1. 调整后的起点可售量与未来计划合计可能超过物理货量。增加 PLAN_ALLOCATION_CONTEXT，按具体 D 的有效 q0 重新检查未分配量；静态增加 ADJUSTMENT_QUANTITY 限制。
2. 仅检查 quantity 的性质，遗漏 sellable_quantity、snapshot_at、adjustment_quantity、adjustment_at。现逐字段拒绝将计划作为库存事实，历史销量日期同样不接受计划性质。
3. 两份不重叠半月来源共同覆盖 30 日时，被要求每份单独覆盖整月。改查逐日覆盖并集，保留每行所属来源期间与 complete 声明检查。
4. 同一实际时刻的快照与调整值矛盾被静默择一。增加 ADJUSTMENT_CONFLICT，时区偏移不同但同一瞬间也能检出，相关 SKU 暂缓。

每项先增加 HTTP 失败用例，再修复并单独运行至通过。Spec 代理最后只读复现确认剩余可行动项 0；Standards 的导入清理由主代理完成。worker 心跳、完整任务重试及分析队列恢复属于任务 06，未为本卡扩建完整队列框架。

汇总：Standards 1 组 P3、Spec 4 项（最严重为供应重复计量）；全部已处理。最终固定候选、完整测试和未验证项见 acceptance-02.md。

收尾在 `6c3ce2a..ccffa4b` 补充单文件 10,000,001 字节检查：原先被字段上限提前变为通用 422，现统一由总额校验返回明确 413／upload_too_large；先补失败断言再修复，同步 OpenAPI。两轴代理仅只读复核该 4 文件增量，均报告剩余可行动项 0。README 的 npm 缓存参数也随增量修正，未修改全局设置。
