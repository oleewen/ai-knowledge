---
name: implement-spec
description: >
  编排已批准的多票实施，显式调用 /implement-spec 时按依赖委派、串行集成并统一验收。
  单票实施交 implement，尚未拆票交 to-tickets。缺少配套能力时停在写入前。
disable-model-invocation: true
---

# 编排规格实施

## 边界

| 负责 | 不负责 |
| --- | --- |
| 恢复现场、调度、接收、组合验证和整体审查 | 替用户决定新需求、自动发布或合入主干 |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

提供已批准的 Feature、权威工单路径和集成目标。先过[写前门禁](references/gates.md)。

## 产出

逐票交接与验收证据、统一报告、集成版本及剩余风险。

## 评测 / 脚本

[批次预检](scripts/dispatch.py) 只读，输入见工作流。
