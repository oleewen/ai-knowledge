---
name: kn-distill
description: >
  按 knowledge.yaml 的 children 核验并提炼下层知识。触发：/kn-distill。分流：非槽位资料 → kn-extract。约束：消费登记不参与；缺失来源不得推断删除。
---

# kn-distill

只蒸馏登记归属范围内的下层知识，并记录本次采用的来源与提交。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 按 children 发现来源、核验快照归属、全量或明确局部提炼 | 非槽位资料（→ kn-extract）；消费登记参与蒸馏；修改子库或关系声明 |

## 最短路径

1. [gates.md](references/gates.md) — 全量阻断、局部范围与授权
2. [workflow.md](references/workflow.md) — 来源核验、预览、执行与留证
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

消费登记不参与。来源只取 `children` 登记项；正式提炼默认读取远端默认分支已提交快照并记录实际提交，显式来源须记录请求值。任一登记来源不可达或不一致时全量提炼停写；明确局部范围后只更新证据充分部分，不据缺失删改旧知识。见[授权与停点](references/gates.md)。

## 产出

上层 overview 中本范围候选的差异、覆盖范围、来源提交或显式来源留证与缺口。脚本：`scripts/distill.py`。

**阶段知识交接**　把运行现状、现行要求与获批目标分开蒸馏。逐条保留版本、范围、生效时间、核实时间、记录时间与证据。目标获批不能证明已上线。违规现状引用有效要求，同一事实冲突留待核实。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`、`tests/test_receipts.py`。路由样本 `evals/routing.json`。
