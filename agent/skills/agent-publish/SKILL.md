---
name: agent-publish
description: >
  发布已验证的 Agent 包组合：只用现有 release_plan 计算变化包的 Git Tag、运行制品与 SHA-256，按组合记录精确 manifest.lock 和验收范围。
  触发：/agent-publish、发布 Agent 包、发布已验证组合。
  分流：知识库发布 → docs-publish；第三方技能更新 → skill-upgrade；包安装与更新 → agent-install。
  约束：默认只规划，不写入；发行须用户明确授权；只发行已验证组合；不将知识库发布或第三方技能更新并入本入口。
---

# agent-publish

把已有发行计划接入 Agent 包发布入口。仅发布有变化的包；运行清单、入口和验收约束见 references。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 已验证组合的锁、制品摘要、验收范围与包级 Tag/制品 | 知识库版本发布（→ docs-publish） |
| 沿用 `releases/<版本>/<包名>` 与 `modules/<name>/v<version>` / `skills/<name>/v<version>` 格式 | 第三方技能追新（→ skill-upgrade） |
| 记录发布组合并交给 `agent-install` 按锁复现 | 安装/升级实现本身（→ agent-install） |

## 最短路径

1. [workflow.md](references/workflow.md) — 运行清单、入口与验收约束
2. [gates.md](references/gates.md) — 授权、组合验证和失败边界
3. [evaluation.md](references/evaluation.md) — 脚本与行为回归跑法
4. [gotchas.md](references/gotchas.md) · [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

输入须包含运行清单、选定根包、已发布版本/摘要与用户验收范围。`release_plan` 只输出变化包；未变化包不重新发行。组合必须通过验收后才可记录；锁、精确版本、制品摘要任一不匹配即拒绝。实际 Tag、制品写入和推送须用户明确授权；本入口不执行知识库发布或第三方技能更新。

## 产出

`releases/<版本>/manifest.lock`、`checksums.sha256`、`compatibility.yaml` 与包级 Tag/运行制品。脚本入口：`scripts/agent-publish.py`。复现由 `agent-install --lock` 执行。
