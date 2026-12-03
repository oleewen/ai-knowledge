# docs-archive 推进协议（binding）

共享契约：

- [intent-clarify.md](../../../references/intent-clarify.md)：写前六项澄清
- [unit-cycle-protocol.md](../../../references/unit-cycle-protocol.md)：`C/M/G/S/F`、单元推进与重开
- [grilling-skill.md](../../../references/grilling-skill.md)：写后烤干

误用见 [anti-patterns.md](anti-patterns.md)。步骤见 [workflow.md](workflow.md)。

## 当前单元

一个目标章节 + 对应 overview 行块。批次确认书收口后，单元只摘录目标与路径，不重复公共六项。

## 写前：确认书

确认书必须承载公共六项，并追加来源、目标、映射、冲突策略、overview 回写策略和方案推荐。**确认书 = 写前意图澄清**。未获写前 `C`，不得写目标或回写 overview。

原始材料只读；overview 仅可回写确认书允许的行。归档正文写入范围限于确认书、目标章节和这些 overview 行。依据见 [知识证据](../../../knowledge/knowledge-evidence.md)。交接按 TODO 协议记录，不扩写实体或其他业务正文。

冲突必须已解决，或用户明确认可保留待确认状态及其影响；仅标注「待确认」不能通过验收。

涉及实体结构化事实变化时，须先按 [实体交接](workflow.md#实体依赖与交接) 完成实体更新并重新核对。依赖未解除或 build 失败时，不写该单元章节、不清空其 overview delta。

## 写入顺序与失败保护

1. 保留来源、目标与 overview 的读取版本；每次写入前核对待写文件及所用来源仍为已核验版本。若已有其他编辑，停下重新核对，不能覆盖。
2. 写目标章节；需要时在章节正文写「来源身份」行（须落在 `{DOC_DIR}/knowledge/`）。
3. 目标成功并通过局部检查后，才回写 overview；回写前再确认目标仍含本轮已验收内容。
4. 任一步失败：停止当前单元归档写入与推进，记录实际状态。目标已成功但 overview 失败仍为未收敛。
5. 仅可恢复本轮 overview 差异；恢复前核对文件仍等于本轮写后版本。存在后续编辑或无法证明版本时，保留现场并报告冲突。
6. 烤干收敛后停等下一动作。

## 必须停下

行内链接缺失或断链；来源/目标冲突无法消解；一次归档多个章节；清理第三列但未明确回写策略；目标体例与来源结构明显不一致。
