---
name: sdx-feature
description: >
  基于已共识的 ANALYSIS 编写或修订六章 FEATURE 功能特性，细化 FR、MVP、依赖与风险。
  触发：/sdx-feature、系统或应用库功能拆分、MVP 规划、FEATURE 分段评审。
  分流：上游需求分析 → sdx-analysis；用户故事与详细验收 → sdx-prd；公司/解决方案 → sdx-domains / sdx-solution。
  约束：仅 KNOWLEDGE_TYPE=system|application；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）；§2 概览独立确认后才展开 FR。
---

# sdx-feature

将同库 `ANALYSIS-{IDEA-ID}.md` 细化为 `{DOC_DIR}/features/FEATURE-{IDEA-ID}.md`。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 六章 FEATURE；FR、MVP、依赖与风险 | 上游 ANALYSIS（→ sdx-analysis） |
| §2 概览门禁后再写 FR；§6.2 链 ADR | 用户故事/详细验收规约（→ sdx-prd） |
| 继承上游 IDEA-ID 与 §6.1 里程碑 | 自拟里程碑；公司/解决方案库写 features/ |

## 最短路径

1. [gates.md](references/gates.md) — 输入停点、概览门禁、ADR
2. [workflow.md](references/workflow.md) — 参数、分段、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认 `system`/`application`；同库已共识 `ANALYSIS-{IDEA-ID}.md`；§6.1 足以拆能力；当前段。缺上游或里程碑过粗 → 停。`F` 不自动跳过概览确认。

## 产出

`{DOC_DIR}/features/FEATURE-{IDEA-ID}.md`；本轮确有的 `{DOC_DIR}/adr/ADR-*.md` 与 `CONTEXT.md`。模板：[feature-template.md](assets/feature-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-feature.sh" --file "$DOC_DIR/features/FEATURE-{IDEA-ID}.md" --strict
```

## 评测 / 脚本

运行时：`scripts/validate-feature.sh`（Bash 5+、Python 3）。维护：聚合 `--suite sdx-feature`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
