---
name: docs-install
description: >
  初始化应用、系统、解决方案或公司知识库，或重建工程的 .docsconfig 安装路径配置。
  触发：/docs-install、首次安装知识库、配置知识库文档目录。
  分流：保留正文的模板升级 → docs-upgrade；仅装 Agent → agent-install；联邦登记 → docs-link；生态技能 → skill-upgrade。
  约束：默认 dry-run；轻流程 C/M/S/F；`--force`/`-r` 须明示授权。
---

# docs-install

把元库模板装到 `--target`，或只重建工程 `.docsconfig`。

## 边界

| 负责 | 不负责 |
| --- | --- |
| knowledge 模板同步到文档子目录；写/重建 `.docsconfig` | 保留正文的结构升级（→ docs-upgrade） |
| 预览备份/重置影响；登记安装源 `type:meta` | 安装 Agent 树（→ agent-install） |
| config 范围只重写路径键与 `AGENT_*` | 联邦槽位登记（→ docs-link）；生态技能追新（→ skill-upgrade） |

重装会备份并重置目标文档树。不向目标复制建联脚本。

## 最短路径

1. [gates.md](references/gates.md) — 授权与特有风险停点
2. [workflow.md](references/workflow.md) — 主线、预览、校核、脚本调用
3. [parameters.md](references/parameters.md) — 参数与示例
4. 异常 → [gotchas.md](references/gotchas.md)；分流误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口 `--target` 与 scope；knowledge 再定 `--meta` / type / mode。默认只预览；非空目标重置与创建工程根须显式 `--force` / `-r`（环境变量不算授权）。knowledge 缺 Perl → 预检停止。

## 产出

`--target` 文档树（knowledge）与/或工程根 `.docsconfig`；可能含备份目录与 `.agents` 链。调用见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时：`scripts/docs-install.sh`、`scripts/docs-config.sh`。维护：聚合 `--suite docs-install`（`cases:`）。跑法 [evaluation.md](references/evaluation.md)；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
