---
name: sdx-design
description: >
  基于 PRD 与 ASD/FUNCTION 编写、修订或校验 DSD 详细设计说明书。
  触发：/sdx-design、DSD 当前段及 API、DDL、业务逻辑、错误码、幂等与时序设计。
  分流：普通编码/SQL → 直接实现；PRD/ASD/TDD → 对应技能。
  约束：默认应用库；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）；纯校验只读。
---

# sdx-design

将已共识需求与架构展开为可实现、可追溯的 DSD。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 三章 DSD；§2 实现级契约与追溯 | 普通接口编码、SQL 修改（→ 实现任务） |
| 新建、补段、只读结构校验 | PRD/ASD/TDD 正文（→ 对应技能） |
| 只读消费中央 ASD/FUNCTION | 在 system/company/solution 自动落详设 |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问、前文回改
2. [workflow.md](references/workflow.md) — 输入缺口、参数、骨架、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；中央来源 → [central-spec-source.md](references/central-spec-source.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认应用文档根；同链 PRD、ASD 与 FUNCTION；`IDEA-ID`/`N`；当前段；可选 `depth`。PRD、ASD、FUNCTION 任一缺失即停问；用户明确授权后方可受限继续，并在 §1.1 标「未核实」。纯校验不启动写作向导。

## 产出

`{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/DSD-{IDEA-ID}-{N}.md`。模板：[dsd-template.md](assets/dsd-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-dsd.sh" --file path/to/DSD-xxx.md
```

## 评测 / 脚本

运行时：`scripts/validate-dsd.sh`（Bash 5+；无参扫描需 `docsconfig.sh`）。维护：聚合 `--suite sdx-design`。判分 [grader.md](agents/grader.md)；约定 [schemas.md](references/schemas.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
