---
name: sdx-srs
description: >
  基于同链已确认 ANALYSIS 拆分 FR、BR、NFR，并把承诺项唯一分配到 MVP。
  触发：/sdx-srs、特性拆分、MVP 规划。
  分流：单期需求 → sdx-prd；需求分析 → sdx-analysis。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-srs

承接已确认 ANALYSIS，交付 SRS 与 MVP 分配。

## 边界

| 负责 | 不负责 |
| --- | --- |
| FR/BR/NFR 拆分与 MVP 唯一分配 | 不扩写详细用例 |
| 登记延期和排除项 | 改写 ANALYSIS 里程碑 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 拆分、校验与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须有同链已确认 ANALYSIS 和里程碑引用。每个 MVP 单独交接，见[授权与停点](references/gates.md)。

## 产出

`SRS-*.md`。脚本：`scripts/srs.py`。

**阶段交接**　阶段 FR 可多对多映射 FT 或带宿主的要求条目（如 FT-EXAMPLE#R1）。核实身份、范围及版本后复用 UC、BR。AC-001 等阶段验收编号不得作为应用能力 AC。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
