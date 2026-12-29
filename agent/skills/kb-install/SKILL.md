---
name: kb-install
description: >
  初始化知识库身份、层级、路径配置和来源，拒绝重置非空目标。
  触发：/kb-install、首次安装知识库、建立库身份。
  分流：分级重置 → kb-reset；对齐发布点 → kb-upgrade；联邦关系 → kb-link。
  约束：默认预览；非空目标停写；轻流程 C/M/S/F。
---

# kb-install

为空目标写入库身份、层级、路径配置和来源。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 初始化身份、层级、路径和来源 | 重置已有库（→ kb-reset） |
| 预览后按批准摘要写入 | 对齐发布点（→ kb-upgrade） |
| 拒绝非空目标 | 联邦建联（→ kb-link） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、初始化与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供目标、身份、层级、来源和路径配置。目标非空时停止，不改走重置，见[授权与停点](references/gates.md)。

## 产出

目标库 `.docsconfig` 和 11 份独立模板，包含本层设计与空联邦清单。脚本：`scripts/install.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
