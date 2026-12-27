---
name: doc-review
description: >
  只读审查受众、结构、表达、一致性、引用及适用契约。不自动修订。
  触发：/doc-review、表达审查、结构审查。
  分流：事实审查 → kn-review；修订 → doc-revise；精简 → doc-simplify。
  约束：只读；业务正确性归领域。
---

# doc-review

只读审查表达与结构，不自动修订。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 报告问题、位置证据、严重程度、影响和建议 | 自动修订 |
| 分开报告机器校验与语义判断 | 事实与知识来源（→ kn-review） |
| 标明未核实范围 | 跨阶段就绪（→ sdx-review） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 只读审查
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

只读，不自动修订。证据不足逐项报告，见[授权与停点](references/gates.md)。

## 产出

只读表达审查报告。脚本：`scripts/review.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
