---
name: sdx-analysis
description: >
  创建或修订系统、应用知识库的七章需求分析 ANALYSIS-{IDEA-ID}.md。
  触发：/sdx-analysis、把业务材料整理成目标/范围/影响/风险/里程碑、续写或评审已有 ANALYSIS。
  分流：FEATURE/PRD/ASD/DSD/TDD → 对应技能；公司域 → sdx-domains；解决方案 → sdx-solution。
  约束：仅 KNOWLEDGE_TYPE=system|application；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-analysis

把业务材料写成业务与产品可评审的需求分析，产物为 `{DOC_DIR}/analysis/ANALYSIS-{IDEA-ID}.md`。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 七章 ANALYSIS；目标、范围、影响、风险、里程碑 | FEATURE / PRD / ASD / DSD / TDD（→ 对应技能） |
| 业务 Qn；技术决策落 ADR + CONTEXT | 公司域（→ sdx-domains）；SOLUTION（→ sdx-solution） |
| 新建或续写当前段；保留已确认前文 | 用空模板覆盖已有文件；ANALYSIS 内列 MVP/FR |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问、ADR 绑定
2. [workflow.md](references/workflow.md) — 参数、骨架、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认 `system`/`application` 与 `DOC_DIR`；材料或主题；IDEA-ID；当前段（默认 §1）；可选 `depth`。缺层分流不停改配置。未提供的数值/时限/职责标缺口，不冒充验收通过。

## 产出

`{DOC_DIR}/analysis/ANALYSIS-{IDEA-ID}.md`；本轮确有的 `{DOC_DIR}/adr/ADR-*.md` 与 `CONTEXT.md`。模板：[analysis-template.md](assets/analysis-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-analysis.sh" --file "$DOC_DIR/analysis/ANALYSIS-{IDEA-ID}.md"
```

## 评测 / 脚本

运行时：`scripts/validate-analysis.sh`（Bash 5+）。维护：聚合 `--suite sdx-analysis`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
