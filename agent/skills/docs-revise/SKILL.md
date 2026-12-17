---
name: docs-revise
description: >
  定向修订 Markdown、注释和配置中的文档性文本，用于术语统一、事实/表述/链接纠错及关联文档同步。
  触发：/docs-revise、用户指定替换映射、术语链式同步。
  分流：整篇结构精简与 SSOT 去重 → docs-simplify；索引重建 → docs-indexing；overview 归档 → docs-archive。
  约束：参数向导；写前意图澄清与事实冲突门禁；单主文件或已确认批次；写前 C + 写后烤干后 C/M/G/S/F；检索许可≠写入许可。
---

# docs-revise

在确认范围内修订同一概念，检查受影响引用，并提供可核对的变更与验证结果。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 术语统一、事实/表述/链接纠错；一层关联候选发现与已确认批次同步 | 整篇结构精简 / SSOT 去重（→ docs-simplify） |
| 烤干后本轮 hunk 的 simplify 遍（共享协议） | 索引重建（→ docs-indexing）；overview 归档（→ docs-archive） |
| knowledge 引用边界核对；无法核实项标待确认 | 补造事实；把检索许可当写入许可；历史引文/契约键盲目批量替换 |

仅收集版本变更供后续索引时：`git log` / `git diff` 取证后转 docs-indexing，不进正文修订。

## 最短路径

1. [gates.md](references/gates.md) — 单元、检索与写入许可
2. [workflow.md](references/workflow.md) — 收口 → 修改 → 烤干 → 下一批
3. [related-doc-discovery.md](references/related-doc-discovery.md) · [semantic-keyword-discovery.md](references/semantic-keyword-discovery.md) · [core-concepts.md](references/core-concepts.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口改动映射、语义边界与关联策略；用户「仅本文件 / 不要关联 / 不要全库搜」为硬边界。标题锚点、ID、配置键、代码字面量与历史引文须单独判断。涉及四层 `knowledge/` 时先读 [modules/knowledge/ontology/model/contracts/governance.md](../../modules/knowledge/ontology/model/contracts/governance.md)。

## 产出

已改文件 diff、验证结果与未处理候选。范围展示：[scope 模板](assets/docs-revise-scope-ack-template.md)。无运行时脚本。

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；跑法 [evaluation.md](references/evaluation.md)。维护：聚合 `--suite docs-revise`。
