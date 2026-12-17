---
name: docs-upgrade
description: >
  将已有知识库按元库 main 发布版本升级，保留本库正文；已有实体与需求包按同类型样例迁移 Profile 或结构；按版本、全量/增量与批次推进。
  触发：/docs-upgrade、升级知识库、选择发布版本、全量/增量升级、分批升级。
  分流：首次初始化 → docs-install；Agent 树 → agent-install；生态技能 → skill-upgrade；联邦登记 → docs-link。
  约束：默认预览；轻流程 C/M/S/F；固定 main；不依赖元库工作区；不清空 DOC_DIR、不覆盖 knowledge-links。 正文事实变化走写前冲突门禁；纯结构迁移须有 diff 证明并记 NOT_APPLICABLE。
---

# docs-upgrade

**结构跟元库目标版本模板，业务正文留本库；先选版本，再选全量/增量，最后分批升级。**一次处理一个工程的文档目录。模型见 [upgrade-model.md](references/upgrade-model.md)。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 从 main 发布提交读取目标模板；版本选择、全量/增量、分批 scaffold、结构重填与未落位处置 | 首次装机 / 清空式重装（→ docs-install） |
| consumer 内容批路径提前收尾、`--rewrite-agent-paths`、最终 global 幂等与 version 推进（upgrade-model §7） | 安装 Agent（→ agent-install）；生态追新（→ skill-upgrade） |
| 真实体九字段、三段正文、身份/结构冲突检查与 Profile 迁移；需求包按应用槽位 `REQUIREMENT-EXAMPLE` 迁移包/阶段/文档结构 | ID/关系语义变更、实体合并拆分（→ docs-build 或治理流程） |
| 槽位真文件可按普通路径升级 | 槽位登记/修复（→ docs-link）；规约跨仓下发（→ sdx-design 只读中央源） |

不再支持指定路径/文件升级。升级范围只由目标版本、全量/增量模式和批次决定；路径参数必须报错。

## 主线

1. **源固定**：有 origin 时 fetch 后只用 `origin/main`；无 origin 时只用本地 `main`。`--ref` 已移除。
2. **选版本**：列出 main 上 `docs-publish: version ...` 发布版本，默认推荐最高版本；同版本只列一次并取最新提交。
3. **选模式**：`incremental` = 重填 `meta@DESIGN.version`→`meta@目标版本` 间有变动的模板部分；`full` = 按目标版本模板全树对齐。同版本只准 `full`。
4. **分批升级**：根文件先一批，之后按顶层目录；每批走 `C/M/S/F`。consumer：`apply-scaffold` 后立即软链/本批路径改写/README；实体与需求包重填后 `--rewrite-agent-paths`；最后 `global` 全树幂等。meta：路径收尾仅 `global`。
5. **收口**：全部批次、`global` 与受众 A/B 通过后，可推进 `DESIGN.version`（过渡期不要求旧基线 assessment）。

## 最短路径

1. [upgrade-model.md](references/upgrade-model.md) — 模板填充模型（binding）
2. [gates.md](references/gates.md) — 版本/模式/批次确认与写后停点
3. [workflow.md](references/workflow.md) — main 源解析、版本、全量/增量、分批主线、脚本调用
4. [parameters.md](references/parameters.md) · [merge-rules.md](references/merge-rules.md)
5. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口工程、元库、目标版本、模式与批次；缺 `.docsconfig` 不得猜。元库工作区未提交改动不参与升级，只读发布 commit 快照。增量要求本库 `DESIGN.version` 在元库存在且为目标祖先，并按版间模板差缩范围；同版本禁止增量，须显式 `full`；全量按目标快照全树，允许 `DESIGN.version` 缺失或元库无该发布，但目标不得低于本库当前版本。已有真实体按同父目录或同级非样例目录对应的具体 `*-EXAMPLE*` 递归迁移；已有需求包优先按应用槽位 `REQUIREMENT-EXAMPLE` 迁移包与阶段索引，缺少样例不猜；已合规实体单列 `实体样例已合规` 但不写，非合规实体才进入 `实体样例对齐`；同级非样例目录已有可映射实体时，不再补样例骨架。脚本只产映射，不把样例正文写入真实体或需求包；样例无 H2-H6 时真实文档整文件胜出。YAML 解析失败、重复键/anchor/merge、ID/title 冲突、样例候选歧义均阻断。不调用会清空 `DOC_DIR` 的 docs-install knowledge 重装；不删本库独有文件；不用元库覆盖 `knowledge-links.yaml`。只升级本库 `KNOWLEDGE_TYPE` 对应层；`meta.dir` 错配须停止。软链不跟随。

## 产出

按批次更新的文档树骨架/重填正文、实体 Profile 迁移、需求包结构迁移、样例映射与阻断清单、每批 `.docs-init/upgrade-*` 备份、consumer 内容批路径提前收尾与 `--rewrite-agent-paths`、最终 global 幂等路径收尾、兼容诊断与（条件满足时）推进后的 `DESIGN.version`。脚本调用见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时：`scripts/docs-upgrade.sh`。维护：聚合 `--suite docs-upgrade`（`cases:`；本地入口 `tests/test_run_cases.sh`）。跑法 [evaluation.md](references/evaluation.md)；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
