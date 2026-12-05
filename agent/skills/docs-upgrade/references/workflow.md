# docs-upgrade 工作流

主线与脚本调用 SSOT。授权见 [gates.md](gates.md)；分类与重填写法见 [merge-rules.md](merge-rules.md)；输入见 [parameters.md](parameters.md)。

一次计划只处理一个工程的文档目录；参数未收口前不写盘。

## 主线

1. 收口工程、meta、目标版本、全量/增量模式与批次。
2. **源解析**：固定 main，读发布 commit 快照；工作区脏不影响。
3. 按 merge-rules 生成当前批动作、实体样例映射与阻断预览；写前走 `C/M/S/F`。
4. 逐批执行内容写入、结构重填、实体 Profile 迁移与未落位处置。
5. 所有内容批次完成后执行 `global`：`.agents` 软链、全树 agent 路径改写、README 注记与最终校验。
6. **验收**：模板、实体、真实实体兼容与跨库；严格 `--check-compat`；受众 A/B。仅 `can_advance_version: true` 且全部批次成功才推进版本。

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
- 同版本升级把所有同版本发布归入一个改动集：增量基线取上一个不同版本发布提交，目标取最新同版本发布提交。
- `--list-versions`：列出去重版本（新到旧），输出推荐最高版本与当前版本；不扫描、不写盘。
- `--version VERSION`：指定目标发布版本；不传时取最高版本。
- 目标版本不得低于本库当前版本。

## 全量与增量

| 模式 | 范围 | 基线要求 |
| --- | --- | --- |
| `incremental` | 只处理当前版本到目标版本变化的路径；实体样例仅结构签名变化时映射 | 当前版本发布提交必须存在，且为目标祖先 |
| `full` | 按目标发布快照全树对齐；不按版本差异缩范围 | 允许当前基线缺失或分叉；目标不得低于当前版本 |

同版本：增量聚合上一个不同版本到最新同版本发布的变化；缺少上一个不同版本发布提交时硬停，提示改用全量。全量允许结构修复。非同类增量最终无差异时报告无操作，提示可选全量，不自动切换。

## 分批

- 批次 ID：`root`（无目录层级文件）、`dir:<顶层目录>`、`global`。
- 根文件先一批，之后按顶层目录；每批包含该批新增骨架、结构重填、整文件覆盖、实体 Profile 迁移与未落位处理。
- 每批先预览，`C` 后执行并验收；失败停止剩余批次，保留已完成写入，不推进版本；修复后从失败批继续。
- 有多个内容批次时 `--apply-scaffold` 必须带 `--batch`；只有一个内容批次可省略。
- `global` 最后执行，不写入业务骨架；完成后才进入整单兼容与版本推进。

## 兼容检查（短）

升级报告须分列：模板对齐、实体 Profile 迁移、真实实体结构/身份/确定性关系兼容、跨库兼容（外库不可读 → 待核实）。模板可先报已对齐；实体或跨库未过 → 整单未闭环。事实真实性记 `NOT_RUN`，不因结构迁移通过。ID、关系语义、合并拆分等业务迁移仍交 docs-build 或治理流程；无授权不得借升级扩写。

来源身份模式已废止（[ADR-001](../../../semantics/schema/okf.md#来源核对)）。`--check-compat` 始终按模板/影响范围/旧基线人工评估门禁；过程来源核对见 [knowledge-evidence](../../../semantics/schema/okf.md#来源核对)。

人工评估与旧基线字段填法以 `--check-compat` 报告中的 `assessment_template` 为准。最终 `--check-compat --assessment …` 仅当无 FAIL/UNVERIFIED/NOT_RUN 且检查面闭合时返回零并给出 `can_advance_version: true`——这是推进版本的必要门禁，仍须完成 A/B 与整单条件。命令本身不改版本、不迁实体。同版本聚合升级完成后 `DESIGN.version` 保持原值。

## 脚本调用

在目标工程根，Bash 5+ / Git / Python 3：

```bash
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --list-versions [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --dry-run --mode incremental|full [--version VERSION] [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --dry-run --batch BATCH --mode incremental|full [--version VERSION] [--meta-path PATH]
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --apply-scaffold --batch BATCH --mode incremental|full [--version VERSION] [--meta-path PATH]

# 最终只读兼容
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat --assessment /path/to/assessment.json
```

脚本只生成实体样例映射，不复制样例或改写真实体。批次预览/scaffold 后的自动诊断允许继续修模板与实体，**不能**据其退出零推进版本。

## 内容批次执行

1. **预览**：脚本生成当前批动作桶及 `实体样例对齐 / 实体迁移阻断`；展示版本、模式、main ref、commit 与批次。
2. **备份与 scaffold**：`C` 后 `--apply-scaffold --batch BATCH`。写前将现有文本安全超集及待重填/覆盖项镜像到 `{仓库路径}/.docs-init/upgrade-{stamp}-<随机>/`；失败不写目标。
3. **结构重填与实体迁移**：从备份内 `重填交接` 读 `source.txt` 与 `templates/`；按 [merge-rules §5](merge-rules.md#5-结构重填agent) 重填 Markdown，按 [§5.1](merge-rules.md#51-实体-profile-迁移agent) 迁移真实体。`[entity-blocked]` 保留原文并阻断。未落位另按 gates 选策略。
4. **批次验收**：检查本批写入、实体迁移、未落位与路径冲突；通过后进入下一批。失败停当前计划，不静默改分类重试。
5. **global**：所有内容批次完成后 `--apply-scaffold --batch global`，统一建 `.agents` 软链、改写 agent 路径、更新 README 注记。
6. **整单验收**：查文档目录、links、备份；运行结构、身份与确定性关系校验，补 `validate-extraction` / `okf-validate` 适用范围；完成三面兼容 + A/B；通过后才可落盘目标版本并停等 `C/M/S/F`。
