---
name: docs-simplify
description: >
  就地精简 Markdown、按金字塔重组正文或将重复定义改为 SSOT 引用。
  触发：/docs-simplify、删冗余、压缩正文，以及 docs-revise 后的整篇或指定 hunk 改善。
  分流：术语统一与定向纠错 → docs-revise；重建索引 → docs-indexing。
  约束：参数向导；写前意图澄清；单文件/hunk/已确认批次；写前 C + 写后烤干后 C/M/G/S/F；疑似跨文件重复须确认真源后才处置。
---

# docs-simplify

在确认范围内改善可读性，保留约束、例外和验收条件。写作原则 SSOT：[modules/core/writing/contracts/simplify.md](../../modules/core/writing/contracts/simplify.md)。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 正文结构、冗余删除、已确认的去重改引用 | 术语链式替换（→ docs-revise） |
| 文件 / hunk / 已确认多文件批次；协议内 simplify 遍只改烤干修订 hunk | 索引重建、归档、实体索引；默认全仓改写或无条件全仓扫描 |
| 保留模板章号、编号实体、必要表行及默认保护契约面 | 静默扩围；把精简变成业务承诺调整；以行数降幅判成功 |

协议内 simplify 遍不另开本技能完整环；revise 已 grilled 后可独立启动并限定 hunk。

## 最短路径

1. [gates.md](references/gates.md) — 单元、追加字段、高风险停点
2. [workflow.md](references/workflow.md) — 锁定 → 澄清 → 改写 → 烤干 → 扩批
3. [core-concepts.md](references/core-concepts.md) · [simplify-principles](../../modules/core/writing/contracts/simplify.md) · [scope 模板](assets/docs-simplify-scope-ack-template.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标路径或候选范围；缺失时先查找再列选项。默认激进精简、排除未点名索引/日志/生成物、不扩批。默认保护 ID、frontmatter 契约字段、稳定锚点、代码/命令字面量和扫描列；日期可刷新。其他契约变更须用户明示。

## 产出

已确认范围内的文件修改，以及变更摘要、验证结果和未决问题。hunk 模式须核对范围外内容未变。

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；跑法 [evaluation.md](references/evaluation.md)。维护：聚合 `--suite docs-simplify`。
