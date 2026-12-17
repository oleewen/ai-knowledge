---
name: sdx-prd
description: >
  基于已共识 FEATURE 的当前 MVP 编写、修订或评审十一章 PRD 产品需求。
  触发：/sdx-prd、系统或应用库用户故事、用例、业务流程与验收细化。
  分流：功能拆分 → sdx-feature；架构/实现设计 → sdx-architect / sdx-design。
  约束：仅 system|application；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）；只读评审不进写入环。
---

# sdx-prd

将 `FEATURE-{IDEA-ID}.md` 的目标 `MVP-{N}` 细化为 `PRD-{IDEA-ID}-{N}.md`。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 十一章 PRD；故事、用例、流程、验收 | FEATURE 拆分（→ sdx-feature） |
| 新建、局部修订、显式重开、只读评审 | ASD/DSD 实现设计（→ sdx-architect / sdx-design） |
| 对齐 FEATURE 当前 MVP；ANALYSIS 仅作背景 | 在 company/solution/meta 推造 requirements/ |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问、前文回改
2. [workflow.md](references/workflow.md) — 定位库、参数、骨架、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标 system/application 与 `DOC_DIR`；已共识 `FEATURE-{IDEA-ID}.md`；`MVP-{N}`；当前段/操作（新建|修订|重开|只读）。缺直接上游 → 转 sdx-feature。只读评审不改正文。

## 产出

`{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/PRD-{IDEA-ID}-{N}.md`。模板：[prd-template.md](assets/prd-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-prd.sh" --file path/to/PRD-xxx.md
```

## 评测 / 脚本

运行时：`scripts/validate-prd.sh`（Bash 5+、Python 3.8+）。维护：聚合 `--suite sdx-prd`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
