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

消费登记不参与。只替换可确认属于本次范围的候选，见[授权与停点](references/gates.md)。

## 产出

上层 overview 本范围候选。 脚本：`scripts/distill.py`。

**阶段知识交接**　把运行现状、现行要求与获批目标分开蒸馏。逐条保留版本、范围、生效时间、核实时间、记录时间与证据。目标获批不能证明已上线。违规现状引用有效要求，同一事实冲突留待核实。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
