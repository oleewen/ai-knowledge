# docs-upgrade 工作流

主线与脚本调用 SSOT。授权见 [gates.md](gates.md)；分类与重填写法见 [merge-rules.md](merge-rules.md)；输入见 [parameters.md](parameters.md)。

一次计划只处理一个工程的文档目录；参数未收口前不写盘。

## 主线

1. 按 parameters 收口工程、meta、ref、路径 → 选定整树或指定路径（互斥）。
2. **源解析**（下节）通过后再读模板 / 展开目录。
3. 按 merge-rules 分类并生成预览；写盘前走 gates 的 `C/M/S/F`。有未落位则 `C` 后再选并入策略。
4. 执行对应模式（整树 / 指定路径）。
5. **验收**：模板对齐 + 真实实体兼容 + 适用跨库兼容；严格 `--check-compat`（见下）；受众 A/B。仅 `can_advance_version: true` 且整单成功才推进版本。

## 源解析

两模式先校验同层来源，再读模板；指定路径也须先校验、后展开。

1. 读 `.docsconfig`；缺失 → 停，提示 `/docs-install`。
2. 无 `--meta-path` 时，links 须恰好一条 `type: meta`；否则停。`dir` 缺省 = `KNOWLEDGE_TYPE`；显式值须完全相等，错配报告两者并停。`--meta-path` 直接取本库层级，不读登记 `dir`。
3. 按下表解析工作区内 path。结构源只能 `{meta_root}/{KNOWLEDGE_TYPE}/`，不得借 `dir` 扫其他层或 `agent/`。

| 来源 | 行为 |
| --- | --- |
| 有效 Git path，工作区脏（含未跟踪） | 停止；即使传了 `--ref` 也不继续 |
| 有效 Git path，已传 `--ref` | fetch 后优先 `origin/$ref`，其次本地 `$ref`；都不存在则停 |
| 有效 Git path，未传 `--ref` | 不 fetch；以当前 HEAD 为历史边界，不默认对齐 main |
| 非 Git path，含四层任一层目录 | 直接使用；有版本号的整树仍须满足下节 Git 发布基线 |
| path 无效，登记有 repository | 临时 clone 完整历史，用 `--ref` 或默认 main；分支不存在则停，不回退 |
| path 无效且无 repository | 停止，不猜来源 |

## 版本范围与推进

| 模式 | 读取内容与范围 |
| --- | --- |
| 整树，目标根 `DESIGN.md` 有 `version` | 在元库所选 ref 可达历史中找当前版本与最高 `docs-publish: version yyyy.MM.dd`（兼容旧 `YYYY.MMdd.patch`）发布提交；只处理两发布点间变化的本层模板，内容固定为目标发布快照 |
| 整树，无 `version` | 整树扫描；读所选 HEAD/ref 或非 Git 目录 |
| 指定路径 | 读所选 HEAD/ref 或非 Git 目录，按名单强制对齐；不做发布差异过滤、不推进整库版本 |

有版本号整树缺任一发布点、元库非 Git、或当前发布点不是目标发布点祖先 → 停止，不降级全量。基线来自**元库**。目标发布号全仓选择，文件范围仅本层。同发布号时，发布后 HEAD 不产生模板增量。

应用 README：`README-s.md` → `README.md`；元库删除项保留本库文件。scaffold 后全树路径重写不受模板差异过滤限制。

`DESIGN.version` = 四层统一内容发布版本，不是实体 schema/工具兼容/验收标记。格式与实体约束按 [统一校验规范](../../../knowledge/knowledge-validation.md)。

**版本最后更新**：scaffold 覆盖 DESIGN 时保留当前版本。仅当整单模板重填、未落位处理、真实实体兼容检查全部完成，并通过校核与 A/B 后，Agent 才写目标 `version` 并核对落盘值。失败/中断/待核实/跳过待处理 → 保留原基线。指定模式覆盖 DESIGN 也须保留本库版本。

### 兼容检查（短）

升级报告须分列：模板对齐、真实实体兼容、跨库兼容（外库不可读 → 待核实）。模板可先报已对齐；实体或跨库未过 → 整单未闭环。指定路径只报已检查范围。需实体迁移 → 列影响交 docs-build 等所属流程；无授权不得借升级扩写。

来源身份模式已废止（[ADR-001](../../../knowledge/adr/ADR-001-remove-source-identity-and-evidence-section.md)）。`--check-compat` 始终按模板/影响范围/旧基线人工评估门禁；过程来源核对见 [knowledge-evidence](../../../knowledge/knowledge-evidence.md)。

人工评估与旧基线字段填法以 `--check-compat` 报告中的 `assessment_template` 为准。最终 `--check-compat --assessment …` 仅当无 FAIL/UNVERIFIED/NOT_RUN 且检查面闭合时返回零并给出 `can_advance_version: true`——这是推进版本的必要门禁，仍须完成 A/B 与整单条件。命令本身不改版本、不迁实体。

## 脚本调用

在目标工程根，Bash 5+ / Git / Python 3：

```bash
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --dry-run [--meta-path PATH] [--ref REF]
# 清单 C 后
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --apply-scaffold [--meta-path PATH] [--ref REF]

# 只读兼容（不读模板、不写文件）
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat
bash /path/to/docs-upgrade/scripts/docs-upgrade.sh --check-compat --assessment /path/to/assessment.json
```

整树预览/scaffold 后的自动诊断允许继续修模板，**不能**据其退出零推进版本。

## 整树执行

1. **预览**：脚本生成 [动作桶](merge-rules.md#3-清单桶脚本)；有版本号时展示 from/to 与两个 commit。校核后按 gates 等 `C/M/S/F`。
2. **备份与 scaffold**：`C` 后 `--apply-scaffold`。写前将现有重填/覆盖项及路径重写普通文本候选镜像到 `{仓库路径}/.docs-init/upgrade-{stamp}-<随机>/`（含根 README）；候选为安全超集。备份失败不写目标。随后复制新增骨架并覆盖根 DESIGN。
3. **路径收尾**（仅 apply；dry-run 不做）：非 meta 建/修 `DOC_DIR/.agents` → `$AGENT_ROOT/$AGENT_DIR`；普通文本中裸 `agent/`、`../agent/`、`~/.agents/` 改相对 `.agents/`（meta 用相对 `agent/`）；不改 IDE 段、不跟随软链；幂等更新普通根 README 的 Agent 注记（README 为软链则跳过）。结构重填/指定模式后来写入的裸路径可能仍保留——当前执行边界。
4. **结构重填**：从备份内 `重填交接` 读 `source.txt` 与 `templates/`，按 [merge-rules §5](merge-rules.md#5-结构重填agent) 重填并列未落位。非 Git 源标 `unversioned`；勿读已清理临时源或后续 HEAD。中断从同一交接与原文备份恢复。未落位另按 gates 选策略。
5. **验收**：查文档目录、links、备份；完成三面兼容 + A/B；通过后按版本规则落盘并停等 `C/M/S/F`。

失败停整单，不静默改分类重试。源/本库同名路径类型冲突 → 预览与实跑非零，写前停止；先定迁移方案再预览。

## 指定路径执行

1. 源解析后按 [parameters 展开](parameters.md#指定路径展开) 取两侧并集并分类。总览显式列 `meta-only`、拒绝项与动作总数；提示本模式不强制 `.docs-init`（依赖 Git）。
2. 总览 `C` 后执行全部可处理项；或 `M` 下钻单文件预览再 `C`。确认前不写任何名单项。
3. Agent 按 [merge-rules §7](merge-rules.md#7-指定路径强制对齐文件模式) 写 scaffold/DESIGN/重填；拒绝项只报告。不调用脚本 `--path` 或整树 apply。
4. 全部预定项处理完（含显式跳过）后报告模板与受影响实体/跨库状态；整单一次 A/B；停等 `C/M/S/F`。未闭环不推进整库版本。
