---
name: sdx-prd
description: >
  只展开当前 MVP 的用户故事、业务流程、异常和验收，交付 PRD。
  触发：/sdx-prd、单期需求、用户故事与验收。
  分流：特性分配 → sdx-srs；架构分配 → sdx-architecture。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-prd

把当前 MVP 的 SRS 范围展开为 PRD。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 当前 MVP 的故事、流程、异常和验收 | 不改变上游功能分配 |
| 新增业务限制交回 Feature | 写 ASD/FSD |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 展开、校验与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

只展开当前 MVP。不改变上游功能分配，见[授权与停点](references/gates.md)。

## 产出

`PRD-*.md`。脚本：`scripts/prd.py`。

**阶段交接**　阶段 FR 可多对多映射 FT 或带宿主的要求条目（如 FT-EXAMPLE#R1）。核实身份、范围及版本后复用 UC、BR。AC-001 等阶段验收编号不得作为应用能力 AC。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
