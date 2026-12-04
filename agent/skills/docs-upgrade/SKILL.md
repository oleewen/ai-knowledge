---
name: docs-upgrade
description: >
  将已有知识库按元库模板升级，保留本库正文；已有实体按同类型实体样例迁移 Profile；支持整树预览与指定文件、目录对齐。
  触发：/docs-upgrade、升级知识库、刷新骨架、对齐 meta 模板、只升级某路径。
  分流：首次初始化 → docs-install；Agent 树 → agent-install；生态技能 → skill-upgrade；联邦登记 → docs-link。
  约束：默认预览；轻流程 C/M/S/F；不清空 DOC_DIR、不覆盖 knowledge-links。
---

# docs-upgrade

**结构跟元库，业务正文留本库；真实实体按具体样例升级。**一次处理一个工程的文档目录。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 整树或指定路径对齐本层模板；结构重填、实体样例映射与未落位处置 | 首次装机 / 清空式重装（→ docs-install） |
| 版本范围内 scaffold、路径收尾、兼容门禁后推进 version | 安装 Agent（→ agent-install）；生态追新（→ skill-upgrade） |
| 真实体九字段、三段正文、身份/结构冲突检查与 Profile 迁移 | ID/关系语义变更、实体合并拆分（→ docs-build 或治理流程） |
| 槽位真文件可按普通路径升级 | 槽位登记/修复（→ docs-link）；规约跨仓下发（→ sdx-design 只读中央源） |

两模式互斥：未指定路径 = 整树（脚本 + Agent 重填）；指定可解析路径 = Agent 强制对齐并集（含 `meta-only`）。像路径但无法解析 → 先澄清，不得默选整树。脚本无 `--path`。

## 最短路径

1. [gates.md](references/gates.md) — 写前/未落位/写后停点
2. [workflow.md](references/workflow.md) — 源解析、版本、整树/指定路径主线、脚本调用
3. [parameters.md](references/parameters.md) · [merge-rules.md](references/merge-rules.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口工程、元库、ref、路径名单；缺 `.docsconfig` 不得猜。已有真实体只按同父目录具体 `*-EXAMPLE*` 迁移，缺少样例不猜；脚本只产映射，不把样例正文写入真实体。YAML 解析失败、重复键/anchor/merge、ID/title 冲突、样例候选歧义均阻断。不调用会清空 `DOC_DIR` 的 docs-install knowledge 重装；不删本库独有文件；不用元库覆盖 `knowledge-links.yaml`。只升级本库 `KNOWLEDGE_TYPE` 对应层；`meta.dir` 错配须停止。软链不跟随。

## 产出

更新后的文档树骨架/重填正文、实体 Profile 迁移、样例映射与阻断清单、可选 `.docs-init` 备份（整树）或受影响实体备份（指定路径）、兼容报告与（条件满足时）推进后的 `DESIGN.version`。脚本调用见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时：`scripts/docs-upgrade.sh`。维护：聚合 `--suite docs-upgrade`（`cases:`；本地入口 `tests/test_run_cases.sh`）。跑法 [evaluation.md](references/evaluation.md)；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../layouts/skills/skill-md.md)。
