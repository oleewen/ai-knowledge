# 知识来源核对（ADR-001）

> **职责**：说明实体/章节**不再**在正文登记「来源身份」或 `## 依据与证据`；来源位置与版本在蒸馏/归档等过程材料中核对。  
> **替代**：见 [ADR-001](adr/ADR-001-remove-source-identity-and-evidence-section.md)。

## 现行规则

1. 实体 Profile 正文仅为三段：`关系`、`跨视角`、`详细说明`（见 [okf-spec](okf-spec.md)）。
2. 不写独立 `EVID-*` 证据文件；`knowledge-evidence.py` 恒返回 `SKIP`，不写操作记录。
3. `docs-extract` / `docs-distill` / `docs-archive` / `docs-build`：来源核对留在会话预览或确认书；落盘只改授权的业务正文。overview 不是原始事实依据。
4. 统一校验对业务事实记 `facts.review: NOT_RUN`（需人工核实）；不再提供 `facts.source_identity`。

## 历史说明

旧「最小记录模板」、来源身份令牌与正文第四段已废止，勿再写入新实体。存量生产库迁移不在本元库强制范围；本仓 EXAMPLE 与模板已按三段对齐。
