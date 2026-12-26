---
name: implement
description: >
  实施明确的小修复、规格片段或单张工单，显式调用 /implement 或接受指定委派。
  多票调度交 implement-spec，只读审查交 code-review。按确认边界测试，委派时只交回证据。
disable-model-invocation: true
---

# 实施一项有界工作

## 边界

| 负责 | 不负责 |
| --- | --- |
| 独立修复、单票验收、受委派实现与相关验证 | 多票编排、替编排器关票、自动发布 |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

提供明确目标或唯一工单引用。先按[写前门禁](references/gates.md)核实配套技能、授权和测试边界。

## 产出

直接报告变更与证据，独立单票内联 Evidence，受委派时向编排器交接。
