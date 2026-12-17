# docs-upgrade 推进协议（binding）

采用 [modules/core/collaboration/contracts/light-flow.md](../../../modules/core/collaboration/contracts/light-flow.md) 的 `C/M/S/F`（无 `G`，不绑意图澄清），遵守 [CONVENTIONS](../../../modules/core/engineering/contracts/CONVENTIONS.md#artifact-gates)。分类与写法见 [merge-rules.md](merge-rules.md)；误用分流见 [anti-patterns.md](anti-patterns.md)。

## 写前事实冲突

执行[写入即事实与冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)。模板迁移、结构重填或实体 Profile 迁移只有在 diff 证明不改业务含义时才可跳过事实扫描；跳过时记录 `facts.conflict_check: NOT_APPLICABLE` 和证明。正文事实、属性、关系、归属或层级发生变化时，必须先完成 `HARD` / `SEMANTIC` / `POSSIBLE` 扫描并重扫快照。`C` 只执行当前批可处理项，不替代语义裁决。

## 写前确认

先完成 [参数](parameters.md) 与 [源解析](workflow.md#源解析)，再展示当前批 dry-run 清单。未获当前批 `C` 不得写盘。

预览须足以核对：

| 公共信息 | 批次信息 |
| --- | --- |
| 文档目录、层级、meta 来源、main 分支、目标版本、模式、`DESIGN.version`→目标版间模板差分摘要（增量）、动作数量、实体样例映射、需求包样例映射、已合规与阻断项 | 当前批 ID、当前批动作、备份位置、本批与后续批关系；增量新增骨架须逐项确认 |
| 覆盖 meta、预期不符或范围调整的结论与推荐选项 | consumer 内容批路径提前收尾与 `global` 全树幂等影响；meta 仅 `global` |

实体预览须逐项列 `样例路径 => 真实体路径`，并说明结构签名、字段/正文变更与阻断原因。已合规实体单列 `实体样例已合规` 且不写；非合规实体才进入 `实体样例对齐`。`C` 只执行当前批预览中的可处理项；`实体迁移阻断` 保留原文，不得因同批 `C` 自动修复。ID、关系语义、合并拆分仍需所属流程授权，禁止借结构迁移静默扩大写入。

## 动作含义

| 动作 | 效果 |
| --- | --- |
| 当前批 `C` | 执行当前批全部可处理项（含实体 Profile 迁移）；阻断项保留；有未落位则随后选策略；consumer 重填后须跑 `--rewrite-agent-paths`（无第二次单独 `C`） |
| `M` | 改版本、模式或批次；亦可下钻当前批动作；新范围须重新确认 |
| 当前批 `S` | 跳过当前批，不新增写入；已写盘不回滚；后续批与版本推进停等 |
| `F` | 仅在当前批已确认前提内推进；不把当前批扩成全部批次，不提前执行 global |
| `global` 批 `C` | 所有内容批次完成后执行全树软链校正、路径改写与 README 注记（幂等兜底） |

```text
批次 <ID>：<动作、路径与改动摘要>
C 执行当前批 / M 改版本、模式或批次 / S 跳过当前批 / F 按当前批推进
```

## 未落位策略

当前批 `C` 后若有未落位，须提供三档；对齐节可先写，未落位待策略确认后才写：

1. **批量文件并入**：当前批所有未落位按原父级并入。
2. **单文件批量并入**：按文件轮转，每文件确认全部未落位按原父级并入。
3. **逐项并入**：一次一项——原父级 / 改挂骨架父 / 原样追加文末 / 跳过。

并入形态见 [merge-rules §5](merge-rules.md#5-结构重填agent)。此处 `S` 只跳过当前未落位项；轻流程 `S` ≠ 全跳过未落位。

## 批次失败与恢复

- 当前批失败：停止剩余批次，保留已完成写入，不推进整库版本。
- 修复后从失败批重新预览与 `C`；已完成批次可复用原确认，不重复写入。
- 任一批实体或需求包阻断、结构/身份/确定性关系失败、待核实或跳过 → 不宣称整体完成。
- 只有全部内容批次与 `global` 完成、受众 A/B 通过，才可推进 `DESIGN.version`（过渡期不要求旧基线 assessment；见 [upgrade-model §7](upgrade-model.md#7-版本推进过渡)）。同版本 `full` 且目标未升高时版本可保持原值。
- 增量模式下「元库有、本库无」的新增骨架：预览列出后**逐项确认**是否 scaffold，不得默认整批新建。
