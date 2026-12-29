---
name: kb-reset
description: >
  按 generated 或 structure 分级重置知识库，预览影响并保留受保护内容。
  触发：/kb-reset、分级重置知识库、修复缺失索引。
  分流：首次初始化 → kb-install；对齐发布点 → kb-upgrade；联邦注销 → kb-link。
  约束：默认预览；拒绝 full 重置；轻流程 C/M/S/F。
---

# kb-reset

按原发布基线补齐缺失的派生产物或模板，保留库身份和联邦关系。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 预览影响与保留项并按级别重置 | 首次初始化（→ kb-install） |
| 核实来源与原基线 | 升级或改身份（→ kb-upgrade） |
| 保留受保护内容 | 联邦注销（→ kb-link） |

## 最短路径

1. [gates.md](references/gates.md) — 级别、来源与保护范围
2. [workflow.md](references/workflow.md) — 预览、重置与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须指定目标和级别。旧调用 full 在预览和应用时均拒绝，见[授权与停点](references/gates.md)。

## 产出

按级别修复后的文档树，以及仍保留的身份与联邦关系。脚本：`scripts/reset.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
