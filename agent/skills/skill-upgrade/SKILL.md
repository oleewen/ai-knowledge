---
name: skill-upgrade
description: >
  升级已安装的第三方生态 skills，并为缺失或失效的来源整理补源候选。
  触发：/skill-upgrade、skills update、已装技能追新或补登记来源。
  分流：本仓 Agent 树 → agent-install；知识库模板 → docs-upgrade；新技能发现 → find-skills。
  约束：默认只读预览；轻流程 C/M/S/F；搜索许可≠安装许可。
---

# skill-upgrade

预览已装生态技能的升级计划，确认后执行并核验。一个计划 = 一个当前单元。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 生态 skills 盘点、预览、确认后 update/add、缺源补源候选 | 本仓 rules/skills/hooks 同步（→ agent-install） |
| 在用户许可下搜索候选来源（不自动安装） | 知识库模板升级（→ docs-upgrade）；纯发现新技能（→ find-skills） |

无自有执行脚本；命令由已核实的生态 CLI 提供。不猜 CLI 参数。

## 最短路径

1. [gates.md](references/gates.md) — 授权范围与轻流程动作
2. [workflow.md](references/workflow.md) — 盘点、补源、执行与核验
3. [parameters.md](references/parameters.md) — 会话参数与 CLI 核实
4. 异常 → [gotchas.md](references/gotchas.md)；误判 → [anti-patterns.md](references/anti-patterns.md)
5. 验收 → [evaluation.md](references/evaluation.md)

## 最少输入 / 风险约束

沿用已给 scope/skills；默认 dry-run。用户未确认前不写安装目录或 lock。网络/认证失败不证明来源失效。未知来源、多候选、本地修改、额外写入目标须在计划中明确。

## 产出

升级/补源结果摘要（成功、失败、跳过、未核实）与剩余决策。主线见 [workflow.md](references/workflow.md)。

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；跑法 [evaluation.md](references/evaluation.md)。无 tests/scripts；未注册聚合 suite。
