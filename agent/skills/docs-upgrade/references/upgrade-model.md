---
type: Design Document
title: docs-upgrade 模板填充模型
status: binding
---
# docs-upgrade 模板填充模型

> **状态**：已确认，binding。与 [workflow.md](workflow.md) / 脚本行为对齐。  
> **范围**：模式、变更判定、版本推进过渡条件。实体 Profile 迁移语义本轮不动。新兼容门禁另轮烤干。

## 1. 目标

升级 = 取元库**指定目标版本**的模板树，用**本库正文**按节填充；不再依赖本库发布基线、同版本聚合基线、或 `--check-compat` 旧基线 assessment。

## 2. 废止

| 废止项 | 原行为 | 新行为 |
| --- | --- | --- |
| 增量发布基线 | 用本库当前发布提交相对目标算路径差 | 不用本库发布提交做范围 |
| 同版本聚合基线 | 回指「上一个不同版本」发布提交 | 同版本禁止 `incremental`，只准 `full` |
| 旧基线 assessment | 推进版本须填旧基线人工评估 | 推进条件不再要求旧基线 assessment |

## 3. 模式

| 模式 | 范围 |
| --- | --- |
| `full` | 目标版本全树模板：元库有的路径均进入 scaffold/重填；本库独有文件仍不删 |
| `incremental` | 仅重填「元库模板在版间有变动」的文件/节；正文仍从本库取 |

两者都不读本库发布基线。差别只在模板覆盖面与版间差分范围。

## 4. 增量变更判定

操作数（唯一）：

1. `meta@{本库 docs/DESIGN.md 的 version}` 模板快照  
2. `meta@{升级目标版本}` 模板快照  

同相对路径比较模板；有差的文件进入范围，节级按第 5 节重填。

硬停（不自动转 `full`）：

- `DESIGN.version` 缺失  
- 元库 main 无该版本发布  
- 该版本发布不是目标版本祖先  

同版本（`DESIGN.version` == 目标版本）：`incremental` 不允许；结构修复只准 `full`。

## 5. 重填粒度

与现有 [merge-rules](merge-rules.md) 一致：**H2–H6 最深标题匹配**。  
结构有差的节按目标模板骨架重填，匹配节正文取本库；已对齐节不动。

## 6. 增量遇「元库有、本库无」

预览列出缺失路径；**逐项确认**是否 scaffold。不默认新建，也不强制改 `full`。

## 7. 版本推进（过渡）

新兼容门禁另定前，推进 `DESIGN.version` 的条件：

1. 全部内容批次完成  
2. `global` 完成  
3. 受众 A/B 通过  

**不再**要求 `--check-compat --assessment` 旧基线或 `can_advance_version` 依赖旧基线字段。  
结构/实体检查与[写入即事实冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)的完整门禁语义 → 后续烤干轮次。

## 8. 本轮明确不动

- 真实体 Profile 迁移、样例映射、阻断规则（保持现状）
- 需求包按应用槽位 `REQUIREMENT-EXAMPLE` 迁移包/阶段/文档结构；样例无 H2-H6 时真实文档整文件胜出
- 完整 `--check-compat` 替代门禁设计  
- `docs-install` / `docs-link` / 实体 ID 语义变更  

## 9. 落地顺序

1. 改 SSOT：`SKILL.md`、references、本文  
2. 改 `scripts/docs-upgrade.sh` 及依赖：增量范围 = 元库版间模板差；同版本禁增量；推进条件按 §7  
3. 更新 `evals/` 与 `tests/cases/`  
4. 同步装机树 `~/.agents/skills/docs-upgrade`  
5. 重写消费库 `TODO-LIST` 中依赖旧基线/assessment 的开放项  

技能 SSOT 路径：`ai-knowledge/agent/skills/docs-upgrade`。

## 10. 已钉决策索引

| ID | 结论 |
| --- | --- |
| 基线 | 三类旧基线全部废止 |
| 模式 | 保留 `full` / `incremental`，语义按 §3–§4 |
| 变更判定 | `meta@DESIGN.version` ↔ `meta@目标版本` 模板差 |
| 异常 | DESIGN/元库版本异常 → 硬停 |
| 同版本 | 只准 `full` |
| 节粒度 | H2–H6 最深匹配 |
| `full` | 目标版本全树模板 |
| 增量缺文件 | 预览逐项确认 |
| 契约落点 | 本文（本目录） |
| 过渡推进 | 批次 + global + A/B，无旧基线 assessment |
| 实现范围 | 文档 + 脚本 + 评测一次齐 |
| 传播 | SSOT 改完同步 `~/.agents` |
| 实体迁移 | 本轮不动 |
