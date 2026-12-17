---
name: sdx-test
description: >
  在 PRD/DSD 交付链中编写、修订或校验 TDD 测试设计文档，覆盖测试策略、用例、数据、环境、进出标准与回归。
  触发：/sdx-test、TDD-*.md 或将 PRD/DSD 转为测试方案。
  分流：TDD 开发/自动化编码/执行报告 → 实现任务；PRD/ASD/DSD → 对应技能。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）；纯校验只读。
---

# sdx-test

**TDD 指测试设计文档**。将已共识需求与设计转为可评审用例；设计产物不代表执行结果。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 六章 TDD；策略、用例、数据、环境、进出标准、回归 | 测试驱动开发、自动化编码、执行报告 |
| 新建、补段、只读结构校验 | PRD/ASD/DSD 正文（→ 对应技能） |
| system/application 落点；缺 DSD 时收窄范围 | 在 solution/company 新建 requirements/ |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问、前文回改
2. [workflow.md](references/workflow.md) — 输入缺口、参数、骨架、校验
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认 system/application 与 `DOC_DIR`；同链可读 PRD；`IDEA-ID`/`N`；当前段；可选 `depth`。缺 PRD 停止；缺 DSD 须收窄并记盲区。纯校验不启动写作向导。

## 产出

`{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/TDD-{IDEA-ID}-{N}.md`。模板：[tdd-template.md](assets/tdd-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-test.sh" --file path/to/TDD-xxx.md
```

## 评测 / 脚本

运行时：`scripts/validate-test.sh`（Bash 5+；无参扫描需 `docsconfig.sh`）。维护：聚合 `--suite sdx-test`。判分 [grader.md](agents/grader.md)；约定 [evaluation.md](references/evaluation.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
