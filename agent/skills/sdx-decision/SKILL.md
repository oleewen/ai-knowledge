---
name: sdx-decision
description: >
  管理 ADR、派生 CONTEXT 台账和替代链。默认 Proposed，审批须有依据。
  触发：/sdx-decision、ADR、决策台账。
  分流：业务取舍 → sdx-analysis；阶段设计取舍留在阶段产物。
  约束：轻流程；只读查询不重建台账；重建前预览差异。
---

# sdx-decision

复用 Decision 管理长期取舍、台账和替代。

## 边界

| 负责 | 不负责 |
| --- | --- |
| ADR 查重、裁决、登记和替代 | 业务取舍（→ sdx-analysis） |
| 默认 Proposed；审批须有依据 | 只读查询时重建台账 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 查询、预览、审批与重建
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

默认 Proposed，审批须有依据。只读查询不重建台账。重建前预览差异，见[授权与停点](references/gates.md)。

## 产出

`ADR-*.md` 与派生 `CONTEXT.md`。脚本：`scripts/decision.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
