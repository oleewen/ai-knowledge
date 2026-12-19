---
name: sdx-feature
description: >
  基于同链已确认 ANALYSIS 拆分 FR、BR、NFR，并把承诺项唯一分配到 MVP。
  触发：/sdx-feature、特性拆分、MVP 规划。
  分流：单期需求 → sdx-prd；需求分析 → sdx-analysis。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-feature

承接已确认 ANALYSIS，交付 FEATURE 与 MVP 分配。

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

须有同链已确认 ANALYSIS 和里程碑引用。每个 MVP 单独交接。

## 产出

`FEATURE-*.md`。脚本：`scripts/feature.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。
