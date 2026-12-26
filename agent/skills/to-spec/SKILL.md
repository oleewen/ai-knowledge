---
name: to-spec
description: >
  将已确认的对话或正式材料整理成可拆票的规格。
  触发：显式调用 /to-spec 整理需求规格。
  分流：需要挑战假设时用 /grilling，拆票用 /to-tickets。
  只确认新增或实质变化的测试接口。
disable-model-invocation: true
---

# 生成本地功能规格

## 边界

| 负责 | 不负责 |
| --- | --- |
| 综合证据、明确可验收行为 | 重开访谈、改正式规约、发布工单 |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

提供已确认的目标或足够明确的正式材料。遇到冲突按[门禁](references/gates.md)处理。

## 产出

默认写入 `.sdd/feature-<slug>/spec.md`，可指定工作空间根。

## 评测 / 脚本

开发时用 `evals/routing.json` 检查路由，按 `tests/ACCEPTANCE.md` 回放行为。
