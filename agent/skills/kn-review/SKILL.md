---
name: kn-review
description: >
  只读审查业务事实、定义、归属、关系、覆盖缺口和来源。触发：/kn-review。分流：修订实体 → kn-build。约束：不执行变更。
---

# kn-review

只读审查事实、归属、关系和来源。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 报告范围、问题、依据、影响和建议 | 执行变更（→ kn-build）；表达审查 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

只读，不执行变更，见[授权与停点](references/gates.md)。

## 产出

只读审查报告。 脚本：`scripts/review.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
