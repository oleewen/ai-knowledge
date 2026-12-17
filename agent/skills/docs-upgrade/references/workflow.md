# docs-upgrade 工作流

主线与脚本调用 SSOT。模型见 [upgrade-model.md](upgrade-model.md)；授权见 [gates.md](gates.md)；分类与重填写法见 [merge-rules.md](merge-rules.md)；输入见 [parameters.md](parameters.md)。

一次计划只处理一个工程的文档目录；参数未收口前不写盘。

## 主线

1. 收口工程、meta、目标版本、全量/增量模式与批次。
2. **源解析**：固定 main，读发布 commit 快照；工作区脏不影响。
3. 按 merge-rules 生成当前批动作、实体与需求包样例映射及阻断预览；判定正文事实是否变化。纯结构迁移须有 diff 证明并记录 `facts.conflict_check: NOT_APPLICABLE`；正文事实变化执行共享三级冲突扫描。写前走 `C/M/S/F`。
4. 逐批执行内容写入、结构重填、实体 Profile 迁移与未落位处置。
5. **consumer 路径**：每个内容批 `--apply-scaffold` 后立即 `.agents` 软链、本批 ADD/OVERWRITE 路径改写、README 注记；重填/迁移后 `--rewrite-agent-paths --batch`；全部内容批完成后 `global` 全树幂等兜底。**meta** 内容批不提前；路径收尾仅 `global`。
6. **验收**：全部批次与 `global`、受众 A/B 通过后可推进版本（过渡条件见 [upgrade-model §7](upgrade-model.md#7-版本推进过渡)）。`--check-compat` 可作诊断；旧基线 assessment 不再作为推进必要条件。验收后唤起 `/docs-ontology generate`（warn-only）；失败只报告告警，不阻断版本推进。

## 源解析

1. 读 `.docsconfig`；缺失 → 停，提示 `/docs-install`。
2. 无 `--meta-path` 时，links 须恰好一条 `type: meta`；否则停。`dir` 缺省 = `KNOWLEDGE_TYPE`；显式值须完全相等，错配报告两者并停。`--meta-path` 直接取本库层级，不读登记 `dir`。
3. 结构源只能是 `{meta_root}/{KNOWLEDGE_TYPE}/`，不得扫其他层或 `agent/`。

| 来源 | 行为 |
| --- | --- |
| 有效 Git path，有 origin | fetch `origin main`；失败即停；只用 `origin/main` |
| 有效 Git path，无 origin | 只用本地 `main`；缺 main 即停 |
| 有效 Git path，工作区脏（含未跟踪） | 不阻断；警告后只读发布 commit，工作区内容不进入升级 |
| path 无效，登记有 repository | clone main 历史；按 main 发布提交解析版本 |
| 非 Git path / path 无效且无 repository | 停止；版本升级必须有 Git main |

`--ref` 已移除：不能用 ref 改变升级对照线。升级来源永远是 main。

## 版本选择

- 发布身份：main 上 `docs-publish: version ...` 提交；不要求 tag。
- 版本规范化沿用 `yyyy.MM.dd`，兼容旧格式；同一规范化版本可对应多个发布提交，列表只展示一次，目标取 main 上最新提交。
- 同版本只准 `full`（按该版本最新发布快照全树对齐）；禁止 `incremental`。
- `--list-versions`：列出去重版本（新到旧），输出推荐最高版本与当前版本；不扫描、不写盘。
- `--version VERSION`：指定目标发布版本；不传时取最高版本。
- 目标版本不得低于本库当前版本。

## 全量与增量

| 模式 | 范围 | 版本前提 |
| --- | --- | --- |
| `incremental` | 只处理 `meta@DESIGN.version`→`meta@目标版本` 模板有差的路径；实体样例仅结构签名变化时映射 | `DESIGN.version` 须在元库存在且为目标祖先；同版本禁止 |
| `full` | 按目标发布快照全树对齐；不按版间差分缩范围 | 允许 `DESIGN.version` 缺失或元库无该发布；目标不得低于当前版本 |

增量范围 = 元库版间**模板**差分，不是本库发布基线。缺 `DESIGN.version`/非祖先时增量硬停，由用户显式改 `full`。增量无差异时报告无操作，提示可选全量，不自动切换。增量遇「元库有、本库无」须预览逐项确认是否 scaffold。

## 分批

- 批次 ID：`root`（无目录层级文件）、`dir:<顶层目录>`、`global`。
- 根文件先一批，之后按顶层目录；每批包含该批新增骨架、结构重填、整文件覆盖、实体 Profile 迁移与未落位处理。
- 每批先预览，`C` 后执行并验收；失败停止剩余批次，保留已完成写入，不推进版本；修复后从失败批继续。
- 有多个内容批次时 `--apply-scaffold` 必须带 `--batch`；只有一个内容批次可省略。
- `global` 最后执行，不写入业务骨架；幂等全树路径收尾后才进入整单兼容与版本推进。

## 兼容检查（短）

升级报告须分列：模板对齐、实体 Profile 迁移、需求包结构迁移、真实实体结构/身份/确定性关系兼容、跨库兼容（外库不可读 → 待核实）。模板可先报已对齐；实体或跨库未过 → 整单未闭环。事实真实性由写前冲突门禁负责；不因结构迁移通过。ID、关系语义、合并拆分等业务迁移仍交 docs-build 或治理流程；无授权不得借升级扩写。

来源身份模式已废止（[ADR-001](../../../modules/knowledge/instance/contracts/okf.md#来源核对)）。过程来源核对见 [knowledge-evidence](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。

`--check-compat`（及可选 `--assessment`）保留作诊断/后续门禁工具；**旧基线 assessment 字段已废止**，过渡期不作为推进 `DESIGN.version` 的必要条件。推进条件见 [upgrade-model §7](upgrade-model.md#7-版本推进过渡)。命令本身不改版本、不迁实体。同版本 `full` 修复完成后若目标未升高，`DESIGN.version` 可保持原值。

## 脚本调用

在目标工程根，Bash 5+ / Git / Python 3：

```bash
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --list-versions [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --dry-run --mode incremental|full [--version VERSION] [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --dry-run --batch BATCH --mode incremental|full [--version VERSION] [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --apply-scaffold --batch BATCH --mode incremental|full [--version VERSION] [--meta-path PATH]
# consumer：本批结构重填/实体迁移完成后
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --rewrite-agent-paths --batch BATCH --mode incremental|full [--version VERSION] [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --apply-scaffold --batch global --mode incremental|full [--version VERSION] [--meta-path PATH]

# 最终只读兼容
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat --assessment /path/to/assessment.json
```

脚本只生成实体样例映射、已合规清单与阻断项，不复制样例或改写真实体。批次预览/scaffold 后的自动诊断允许继续修模板与实体，**不能**据其退出零推进版本。

## 内容批次执行

1. **预览**：脚本生成当前批动作桶及 `实体样例对齐 / 实体样例已合规 / 实体迁移阻断`；展示版本、模式、main ref、commit 与批次。
2. **备份与 scaffold**：`C` 后 `--apply-scaffold --batch BATCH`。写前将现有文本安全超集及待重填/覆盖项镜像到 `{仓库路径}/.docs-init/upgrade-{stamp}-<随机>/`；失败不写目标。consumer 另立即：`ensure` `.agents`、改写本批 ADD/OVERWRITE、幂等 README 注记（ADD/OVERWRITE 空则跳过改写循环仍做软链与注记）。meta 不做此提前收尾。
3. **结构重填与实体迁移**：从备份内 `重填交接` 读 `source.txt` 与 `templates/`；按 [merge-rules §5](merge-rules.md#5-结构重填agent) 重填 Markdown，按 [§5.1](merge-rules.md#51-实体-profile-迁移agent) 迁移真实体；`[entity-compliant]` 只展示不写，`[entity-blocked]` 保留原文并阻断。未落位另按 gates 选策略。
4. **consumer 第二次路径改写**：重填/迁移后必须 `--rewrite-agent-paths --batch BATCH`（同批已 `C`，无第二次单独确认）：`ensure` 软链 + 改写本批 RESTRUCTURE/ENTITY_ALIGN 实体/ADD/OVERWRITE + README 注记。meta 禁止该旗标（硬错）。
5. **批次验收**：检查本批写入、实体迁移、未落位、路径改写与路径冲突；通过后进入下一批。失败停当前计划，不静默改分类重试。
6. **global**：所有内容批次完成后 `--apply-scaffold --batch global`，全树幂等：软链校正、agent 路径改写、README 注记。
7. **整单验收**：查文档目录、links、备份；可跑结构/身份诊断与 `--check-compat`；完成全部批次 + `global` + A/B 后，按 [upgrade-model §7](upgrade-model.md#7-版本推进过渡) 落盘目标版本并停等 `C/M/S/F`。
