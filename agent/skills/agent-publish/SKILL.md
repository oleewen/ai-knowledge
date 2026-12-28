---
name: agent-publish
description: >
  在本地组合已验证的 Agent 包发行计划，只记录变化包、精确锁和制品摘要。
  触发：/agent-publish、发布 Agent 包、发布已验证组合。
  分流：知识库发布 → kb-publish；第三方技能更新 → agent-upgrade；包安装 → agent-install。
  约束：默认只规划；发行限本地组合；未授权不推送、不打远端 Tag。
---

# agent-publish

把已有发行计划接入 Agent 包发布入口。仅发布有变化的包；运行清单、入口和验收约束见 references。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 已验证组合的锁、制品摘要、验收范围与包级 Tag/制品 | 知识库版本发布（→ kb-publish） |
| 沿用 `releases/<版本>/<包名>` 与 `modules/<name>/v<version>` / `skills/<name>/v<version>` 格式 | 第三方技能追新（→ agent-upgrade） |
| 记录本地发布组合并交给安装入口按锁复现 | 安装/升级实现本身（→ agent-install） |

## 最短路径

1. [workflow.md](references/workflow.md) — 运行清单、入口与验收约束
2. [gates.md](references/gates.md) — 授权、组合验证和失败边界
3. 源码仓库的 `../../dev/testing/README.md` — 运行确定性回归与发行门禁
4. [gotchas.md](references/gotchas.md) · [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

指定干净的源码提交、官方 Git 工作副本、组合版本、根包约束和组合验收用例。仅在双套回归、架构检查、隔离安装和组合验收均通过后记录精确锁与制品 SHA-256。不将知识库发布或第三方技能更新并入本入口，实际 Tag、制品写入与推送须明确授权，见[授权与停点](references/gates.md)。

## 产出

本地 `releases/<版本>/` 包含索引、精确锁、验收记录与 `plan.json`。使用 `scripts/publish.py`，兼容文件名 `scripts/agent-publish.py` 执行同一入口。仅显式安装本技能。
