---
name: sdx-review
description: >
  按指定产物、交接目标和基线做只读追溯与就绪报告。
  触发：/sdx-review、跨阶段审查、交接就绪。
  分流：表达审查 → doc-review；事实审查 → kn-review。
  约束：只读；不修改正文；不代签审批；不调用其他技能。
---

# sdx-review

只读检查覆盖、漂移、决策和基线，报告交接就绪。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 遗漏、冲突、漂移和无法核实的引用 | 不修改正文 |
| 按受影响范围报告阻断 | 代签审批或调用其他技能 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 只读审查
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

只读。缺失检查列为未完成。不修改正文，见[授权与停点](references/gates.md)。

## 产出

只读追溯与就绪报告。脚本：`scripts/review.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
