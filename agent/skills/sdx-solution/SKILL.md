---
name: sdx-solution
description: >
  在解决方案知识库创建、续写或修订 SOLUTION-{IDEA-ID}.md，分析业务目标、产品职责边界与跨产品协作。
  触发：/sdx-solution、解决方案分析、交付包切分、主数据主权、技术约束、方案级交付计划成文。
  分流：公司域设计 → sdx-domains；系统/应用需求分析 → sdx-analysis；单独术语解释 / 通用咨询 → 非本技能。
  约束：仅 KNOWLEDGE_TYPE=solution|sln；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-solution

生成 `{DOC_DIR}/solutions/SOLUTION-{IDEA-ID}.md`：七章解决方案分析。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 七章 SOLUTION；产品职责、跨产品协作、方案级里程碑 | 公司域设计（→ sdx-domains） |
| 已确认系统映射说明；事实/拟议/待核实分离 | 系统/应用 ANALYSIS 与 FR/MVP 清单（→ sdx-analysis） |
| 新建首份/后继、续写指定草稿；线性 parent | 创建 knowledge 实体；推演系统承接；接口/库表详设 |

## 最短路径

1. [gates.md](references/gates.md) — 写入约束、硬停、烤干
2. [workflow.md](references/workflow.md) — 参数、旧稿映射、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认 `solution`/`sln` 与 `DOC_DIR`；模式（新建首份/后继/续写）；IDEA-ID；当前段。前驱已有后继或续写目标不明 → 停。未核实实体/关系不得写成事实。

## 产出

`{DOC_DIR}/solutions/SOLUTION-{IDEA-ID}.md`。模板：[solution-template.md](assets/solution-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-solution.sh" --file "$DOC_DIR/solutions/SOLUTION-{IDEA-ID}.md"
```

## 评测 / 脚本

运行时：`scripts/validate-solution.sh`（Bash 5+）。维护：聚合 `--suite sdx-solution`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
