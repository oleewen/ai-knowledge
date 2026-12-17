# docs-extract 工作流

主线：参数收口 → 筛选 → 比对 → 预览/落盘 → 验收烤干。门禁见 [gates.md](gates.md)；筛选与写入口径见 [extract-spec.md](extract-spec.md)。

## 参数向导

收口 `--sources`、`--overview`、关键词范围和是否 `--dry-run`；已给参数直接采用。先只读核对目标、附录及来源。dry-run 参数明确即可预览；正式写入按 gates 完成写前意图清单。

原始资料目录 `solutions/`、`ideas/`、`analysis/`、`features/`、`requirements/` 等只在本技能读取并提炼到 overview；不得直接写 knowledge 实体或章节。实体构建须等 docs-archive 完成归档后交 docs-build。

## 执行

1. **筛选**：按 extract-spec 归一化 sources，生成带来源位置、命中词与目标章节的候选。无命中：报告原因、保持目标不变，结束单元。
2. **比对**：读命中章节要求与知识正文，形成 delta 和 A/U/D；执行 HARD/SEMANTIC/POSSIBLE 冲突扫描。保留旧待归档项；缺依据或任一级未决冲突先澄清。
3. **预览或写入**：dry-run 用下表；正式模式只改确认的第三列 — 「落盘与失败」。全部已覆盖时不改第三列。预览须列来源位置。
4. **验收与烤干**：按 [quality-checklist.md](quality-checklist.md) 查实际产物；收敛后停等，不自动扩批。需要实体时，先交 docs-archive 将 overview delta 归档到 knowledge 章节，再由 docs-build 构建。

## dry-run 输出

| 分区 | 内容 |
| --- | --- |
| 将写入 | 目标行、A/U/D、新 delta；已有待归档时说明保留/替换范围 |
| 跳过（已覆盖） | 要点与知识正文的覆盖依据；旧第三列相同待归档项须单独说明，不能称正文已覆盖 |
| 无命中 | 无候选的来源/目标行及简短原因 |
| 冲突门禁 | `facts.conflict_check`、扫描范围、冲突项、裁决动作与来源/目标快照；未决项不得进入“将写入” |

空分区写「无」。已覆盖 >10 行时输出统计与样例，用户 `M` 可展开。扫描排除项另附说明，不混作「语义无命中」。预览不写目标、附录或日志。

## 落盘与失败

- 写前保留来源与 overview 读取版本；先在内存/临时副本构造，核对业务差异仅涉本轮第三列。overview 每次整体替换。
- 替换前确认仍与已核验版本一致；已被他人修改则停，重读后重核，不覆盖并发编辑。
- 写入失败或验收异常：记录实际状态并停推。仅文件未被他人续改时可恢复本轮差异；否则保留现场并报告冲突。
- 无命中、全部已覆盖时不替换第三列。dry-run 不写任何文件。不写 `DISTILL-LOG`、治理证据或全量运行史；不代做归档或改知识正文。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；可开下一批来源或另一 overview |
| `M` | 按反馈修订当前提炼结果 |
| `G` | 深烤当前单元 |
| `S` | 精简当前单元（链 simplify 原则） |
| `F` | 结束本技能回合（不等于剩余意图已批） |

单个 overview 提炼结果（含 dry-run）默认必须烤干；重点：范围与依据、delta/旧项、引用边界、受众 A/B/C/E。按 [modules/core/collaboration/contracts/grilling.md](../../../modules/core/collaboration/contracts/grilling.md) 调用 grilling 或其 fallback。受众见 [quality-checklist.md](quality-checklist.md) 差额 + [共享受众](../../../modules/core/writing/contracts/audience.md)；全过可静默。

## 命令示例

会话调用，不在终端执行：

```text
/docs-extract --sources docs/design.md docs/adr/ --overview system/knowledge/overview/billing-overview.md --dry-run
/docs-extract --sources "退款申请须先审批，审批完成后通知申请人。" --overview application/knowledge/overview/order-overview.md --dry-run
```

本技能不写独立证据文件；来源核对止于会话预览（[ADR-001](../../../modules/knowledge/instance/contracts/okf.md#来源核对)）。
