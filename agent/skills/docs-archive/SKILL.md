---
name: docs-archive
description: >
  将四层 knowledge overview 的已确认内容归档到其行内副标题指向的视角章节，再按策略回写 overview。
  触发：/docs-archive、overview 行归档、冲突核对和索引壳回写。
  分流：第三列提炼 → docs-extract；联邦槽位上行 → docs-distill；实体/INDEX 第四章 → docs-build；术语链 → docs-revise。
  约束：确认书=写前意图澄清；单章节+行块当前单元；写前 C + 写后烤干。
---

# docs-archive

按 overview 第三列 delta 更新行内副标题链接指向的章节，再按确认书回写该行。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 确认书收口；写目标章节；按策略回写 overview 行；索引壳导航 | 第三列提炼（→ docs-extract）；槽位上行（→ docs-distill） |
| `[A]`/`[U]`/`[D]` 闭环；冲突显式裁决 | 实体 ID/属性/关系变更（先交 docs-build）；术语链（→ docs-revise）；整篇精简（→ docs-simplify） |
| 保留行内副标题链接；引用边界核对 | 猜路径/ID；未获写前 C 写目标或回写；自动推进下一单元 |

## 最短路径

1. [gates.md](references/gates.md) — 单元、确认书、写入顺序与失败保护
2. [workflow.md](references/workflow.md) — 探索 → 确认书 → 写目标 → 回写 → 烤干
3. [core-concepts.md](references/core-concepts.md) · [links-and-index.md](references/links-and-index.md) · [archive-template](assets/archive-template.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

确认书承载公共六项 + 来源/目标/映射/冲突策略/overview 回写策略/方案推荐。未获写前 `C` 不写目标、不回写 overview。实体结构化变化 → 先交 docs-build，保留章节与 overview delta。并发编辑按 gates 保留现场。

## 产出

目标视角章节 + 确认书允许的 overview 行回写（`—` 或索引壳）。模板：[archive-template.md](assets/archive-template.md)。无运行时脚本。

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；跑法 [evaluation.md](references/evaluation.md)。维护：`python3 -B -m unittest discover -s tests -v`（技能目录内）。
