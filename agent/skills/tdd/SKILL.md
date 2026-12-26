---
name: tdd
description: >
  在公开接口逐个验证行为，先红后绿。
  触发：/tdd 或测试先行修复缺陷或实现功能。
  分流：只读审查提交用 code-review。
  沿用已确认的公开接口，只确认新增或实质变化的接口。
---

# TDD 测试驱动开发

## 边界

| 负责 | 不负责 |
| --- | --- |
| 测试先行修复缺陷或实现功能 | 只读审查提交用 code-review |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

沿用已确认的公开接口，只确认新增或实质变化的接口。普通工程可直接使用，无需工作空间或工单系统。

## 产出

在授权路径交付测试和最小实现，在会话报告红绿证据与盲区。
