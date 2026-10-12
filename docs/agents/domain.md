# Domain Docs

本仓库采用 single-context。

## 文档位置与读取规则

- 领域词汇及已确定的上下文：根目录 `CONTEXT.md`。
- 架构决策：`docs/adr/`。
- 探索代码前，读取存在的 `CONTEXT.md` 和与当前工作相关的 ADR。
- 文档尚不存在时继续当前工作；不因缺少文档而预先生成。后续通过 `grill-with-docs` / `domain-modeling`，在术语或决策实际确定且获授权时创建。

## 使用规则

- 使用 `CONTEXT.md` 已定义的领域词汇，避免漂移到未约定的同义词。
- 未定义的概念先判断是否必要；必要的词汇缺口交由 `domain-modeling` 澄清。
- 与现有 ADR 冲突时明确指出冲突，不静默覆盖。
