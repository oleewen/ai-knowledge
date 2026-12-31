---
name: agent-upgrade
description: >
  升级已安装的本仓组件或第三方技能，按来源分别计划、授权和核验。
  触发：/agent-upgrade、更新本仓 Agent 包、第三方生态技能追新。
  分流：尚未安装 → agent-install；同版重装 → agent-install；历史知识库结构迁移 → kb-migrate。
  约束：默认只读预览；本仓与第三方分别核权；轻流程 C/M/S/F。
---

# agent-upgrade

按来源升级已安装资源。本仓走精确锁，第三方走独立策略，互不替代。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 本仓已装包的版本变更与无关版本保留 | 首次安装（→ agent-install） |
| 第三方技能盘点、预览、确认后更新 | 修复缺失文件且不换版本（→ agent-install） |
| 一个来源失败时保留另一来源已成功结果 | 知识库历史结构迁移（→ kb-migrate） |

## 最短路径

1. [gates.md](references/gates.md) — 分源授权与失败停写
2. [workflow.md](references/workflow.md) — 盘点、计划、执行与核验
3. [parameters.md](references/parameters.md) — 来源参数与第三方 CLI 核实
4. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

声明来源种类，本仓升级给出环境及正式源和包名，或指定环境与精确锁。第三方须先核实 CLI，搜索许可不等于安装许可。失败停写，不自动换源或重试，见[授权与停点](references/gates.md)。

## 产出

分源升级结果：成功、失败、跳过与未核实。脚本：`scripts/upgrade.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。行为用例 `evals/evals.json`，路由样本 `evals/routing.json`。
