---
name: docs-upgrade
description: >
  将已有知识库按元库 main 发布版本升级，保留本库正文；已有实体按同类型实体样例迁移 Profile；按版本、全量/增量与批次推进。
  触发：/docs-upgrade、升级知识库、选择发布版本、全量/增量升级、分批升级。
  分流：首次初始化 → docs-install；Agent 树 → agent-install；生态技能 → skill-upgrade；联邦登记 → docs-link。
  约束：默认预览；轻流程 C/M/S/F；固定 main；不依赖元库工作区；不清空 DOC_DIR、不覆盖 knowledge-links。
---

# docs-upgrade

**结构跟元库 main 发布快照，业务正文留本库；先选版本，再选全量/增量，最后分批升级。**一次处理一个工程的文档目录。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 从 main 发布提交读取结构；版本选择、全量/增量、分批 scaffold、结构重填与未落位处置 | 首次装机 / 清空式重装（→ docs-install） |
| 全部批次完成后执行路径收尾、兼容门禁与 version 推进 | 安装 Agent（→ agent-install）；生态追新（→ skill-upgrade） |
| 真实体九字段、三段正文、身份/结构冲突检查与 Profile 迁移 | ID/关系语义变更、实体合并拆分（→ docs-build 或治理流程） |
| 槽位真文件可按普通路径升级 | 槽位登记/修复（→ docs-link）；规约跨仓下发（→ sdx-design 只读中央源） |

不再支持指定路径/文件升级。升级范围只由目标版本、全量/增量模式和批次决定；路径参数必须报错。

## 主线

1. **源固定**：有 origin 时 fetch 后只用 `origin/main`；无 origin 时只用本地 `main`。`--ref` 已移除。
2. **选版本**：列出 main 上 `docs-publish: version ...` 发布版本，默认推荐最高版本；同版本只列一次并取最新提交。
3. **选模式**：`incremental` 处理版本差异；当前已同版本时聚合上一个不同版本到最新同版本发布的变化；`full` 按目标发布快照全树对齐。
4. **分批升级**：根文件先一批，之后按顶层目录；每批走 `C/M/S/F`。最后单独执行 `global` 路径收尾。
5. **收口**：全部批次、实体迁移、兼容门禁与受众 A/B 通过后，才推进 `DESIGN.version`。

## 最短路径

1. [gates.md](references/gates.md) — 版本/模式/批次确认与写后停点
2. [workflow.md](references/workflow.md) — main 源解析、版本、全量/增量、分批主线、脚本调用
3. [parameters.md](references/parameters.md) · [merge-rules.md](references/merge-rules.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口工程、元库、目标版本、模式与批次；缺 `.docsconfig` 不得猜。元库工作区未提交改动不参与升级，只读发布 commit 快照。增量要求当前发布提交存在且为目标祖先；同版本增量要求存在上一个不同版本发布提交，否则硬停并改用 `full`；全量允许当前基线缺失/分叉，但目标版本不得低于本库当前版本。已有真实体只按同父目录具体 `*-EXAMPLE*` 迁移，缺少样例不猜；脚本只产映射，不把样例正文写入真实体。YAML 解析失败、重复键/anchor/merge、ID/title 冲突、样例候选歧义均阻断。不调用会清空 `DOC_DIR` 的 docs-install knowledge 重装；不删本库独有文件；不用元库覆盖 `knowledge-links.yaml`。只升级本库 `KNOWLEDGE_TYPE` 对应层；`meta.dir` 错配须停止。软链不跟随。

## 产出

按批次更新的文档树骨架/重填正文、实体 Profile 迁移、样例映射与阻断清单、每批 `.docs-init/upgrade-*` 备份、最终 global 路径收尾、兼容报告与（条件满足时）推进后的 `DESIGN.version`。脚本调用见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时：`scripts/docs-upgrade.sh`。维护：聚合 `--suite docs-upgrade`（`cases:`；本地入口 `tests/test_run_cases.sh`）。跑法 [evaluation.md](references/evaluation.md)；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../layouts/skills/skill-md.md)。
