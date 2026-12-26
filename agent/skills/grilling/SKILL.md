---
name: grilling
description: >
  按决策依赖追问，用反例核对假设。
  触发：/grilling、grill me 或要求逐轮挑战方案。
  分流：已有明确结论要写规格时用 /to-spec。
  等待用户确认后再交接。
---

# 分轮挑战需求

## 边界

| 负责 | 不负责 |
| --- | --- |
| 调查事实、提出建议、核对决定 | 代替用户决策、写规格或实施 |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

给出一个想法或待决问题即可单独开始。遇到冲突按[门禁](references/gates.md)处理。

## 产出

在对话中交接用户确认的决策摘要。

## 评测 / 脚本

开发时用 `evals/routing.json` 检查路由，按 `tests/ACCEPTANCE.md` 回放行为。
