---
name: to-tickets
description: >
  将明确需求、规格或 SDX 交付物拆成可验收工单。
  显式使用 /to-tickets 拆票或补票。整理规格用 to-spec，执行单票用 implement。
  先展示覆盖和阻塞关系，用户批准后才发布。
disable-model-invocation: true
---

# 拆解与发布工单

## 边界

| 负责 | 不负责 |
| --- | --- |
| 切片、覆盖核对、依赖图和本地发布 | 修改正式规约、认领、实施和验收签字 |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [gotchas.md](references/gotchas.md)

## 最少输入 / 风险约束

提供明确目标和已确认行为即可规划。按[门禁](references/gates.md)核对接口、目标目录和本轮批准范围。

## 产出

活动 Feature 下的 `issues/<id>-<slug>.md`，复杂切换按需附 `plan.md`。

## 评测 / 脚本

[发布脚本](scripts/publish.py)默认预览。开发回放见 tests/。
