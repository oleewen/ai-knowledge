---
name: agent-install
description: >
  将 ai-knowledge 元库的 Agent 资源安装或更新到 ~/.agents，并为指定 IDE 建立软链。
  触发：/agent-install、安装本仓 rules/skills/hooks、配置 IDE 共享 Agent 树。
  分流：知识库初始化 → docs-install；第三方生态技能升级 → skill-upgrade。
  约束：默认 dry-run；轻流程 C/M/S/F；不写工程 .docsconfig。
---

# agent-install

把元库 Agent 树装入 `$HOME/.agents`，并按 IDE 建链接。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 同步 rules/skills/hooks/scripts/semantics/layouts/protocols/CLI 到实体树并链 IDE | 创建或修改工程 `.docsconfig`（→ docs-install） |
| 写入实体树 `configs` 的 `WORK_SPACE` | 升级第三方生态 skills（→ skill-upgrade） |
| 预览计划、实跑授权、产物校核 | 在安装副本内跑研发测试/评测 |

实体始终在 `$HOME/.agents`；`--target` 只定 IDE 软链父目录。安装过滤见 [parameters.md](references/parameters.md#安装过滤)。

## 最短路径

1. [gates.md](references/gates.md) — 写盘授权与失败边界
2. [workflow.md](references/workflow.md) — 主线、预览、校核、脚本调用
3. [parameters.md](references/parameters.md) — 参数与平台适配
4. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

沿用已给 `meta/scope/target/agents/workspace`；缺口按 parameters 补齐。先 dry-run，对照 gates 获实跑 `C` 后再去 `--dry-run`。推断 `WORK_SPACE` 与全局冲突时必须用户选择，不得自行改参绕过。

## 产出

`$HOME/.agents` 实体树 + `--target` 下 IDE 链接；可选更新 `configs/WORK_SPACE`。调用示例见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时脚本：`scripts/agent-install.sh`。维护：聚合 `--suite agent-install`（`cases:`）。行为用例 [evals.json](evals/evals.json)，跑法 [evaluation.md](references/evaluation.md)，判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-md.md](../../layouts/skills/skill-md.md)。
