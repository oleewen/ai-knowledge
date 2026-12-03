---
name: sdx-architect
description: >
  基于已共识 PRD 创建或修订 ASD 架构设计，明确系统/应用边界、服务变更和需求规约摘要。
  触发：/sdx-architect、ASD 或 spec-asd 概设请求。
  分流：实现级 API/DDL/DSD → sdx-design；缺 PRD → sdx-prd。
  约束：仅 system|application；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-architect

将已确认 PRD 转成可评审的三章 ASD：设计概述、架构设计、需求规约。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 三章 ASD；边界、取舍、服务变更、规约摘要 | 实现级 API/DDL/错误码（→ sdx-design） |
| 可选 `spec-asd-*`；系统联邦概要 | FEATURE/PRD 正文（→ sdx-feature / sdx-prd） |
| 新建或续写当前段；保留已确认前文 | 在 company/solution 推造 requirements/ |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问、前文回改
2. [workflow.md](references/workflow.md) — 类型、参数、骨架、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标 system/application 与 `DOC_DIR`；同链已共识 `PRD-{IDEA-ID}-{N}.md`；当前段/操作；可选 `depth`、`spec-asd-*`。缺 PRD → 转 sdx-prd。类型不支持时停在路由，不建骨架。

## 产出

`{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/ASD-{IDEA-ID}-{N}.md`；可选 `{DOC_DIR}/specs/spec-asd-{IDEA-ID}-{N}-{app-name}.md`。模板：[asd-template.md](assets/asd-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-asd.sh" --strict --file path/to/ASD-xxx.md
```

## 评测 / 脚本

运行时：`scripts/validate-asd.sh`（Bash 5+、`docsconfig.sh`）。维护：聚合 `--suite sdx-architect`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../references/skill-skeleton.md)。
