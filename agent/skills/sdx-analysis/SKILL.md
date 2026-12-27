---
name: sdx-analysis
description: >
  确认问题、边界、影响、风险和可追溯里程碑，交付 ANALYSIS。
  触发：/sdx-analysis、需求分析、目标与里程碑。
  分流：特性拆分 → sdx-srs；方案交付包 → sdx-solution。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-analysis

把原始需求、变更或方案交付包转成可确认的 ANALYSIS。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 问题、边界、影响、风险和里程碑 | 不分配 FR 或 MVP |
| 分析确认与交接就绪分开判断 | 扩写 SRS/PRD |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 分析、校验与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

原始需求可独立进入。方案交付包是条件输入，见[授权与停点](references/gates.md)。

## 产出

`ANALYSIS-*.md`。脚本：`scripts/analysis.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
