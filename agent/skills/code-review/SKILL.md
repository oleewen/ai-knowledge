---
name: code-review
description: >
  从指定起点只读审查工程规范与行为符合度。
  触发：/code-review 或审查分支、PR 或未提交变更。
  分流：测试先行修改用 tdd。
  固定起点和候选版本，两个方向独立报告。
---

# Code Review 代码审查

## 边界

| 负责 | 不负责 |
| --- | --- |
| 审查分支、PR 或未提交变更 | 测试先行修改用 tdd |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

固定起点和候选版本，两个方向独立报告。普通工程可直接使用，无需工作空间或工单系统。

## 产出

在会话分别报告工程规范和行为符合度，列明阻断项、证据缺口与建议。
