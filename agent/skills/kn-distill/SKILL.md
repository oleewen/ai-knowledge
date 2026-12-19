---
name: kn-distill
description: >
  将已核实归属范围内的下层知识逐级上行。触发：/kn-distill。分流：非槽位资料 → kn-extract。约束：消费登记不参与。
---

# kn-distill

只蒸馏归属范围内的下层知识。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 经 Federation 限定归属；只替换本范围候选 | 非槽位资料（→ kn-extract）；消费登记参与蒸馏 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

消费登记不参与。只替换可确认属于本次范围的候选。

## 产出

上层 overview 本范围候选。 脚本：`scripts/distill.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。
