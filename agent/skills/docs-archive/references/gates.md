# docs-archive 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权；本技能以确认书承载 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 写前事实冲突

执行[写入即事实与冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)。归档前检查目标章节与对应实体、同章节、相邻实体和 overview 行：

- `HARD`：可读联邦内的身份或重复落盘冲突。
- `SEMANTIC`：定义、属性、关系、归属、层级或章节叙事不一致。
- `POSSIBLE`：标题、别名、关键词和同义词候选。

确认书写入 `facts.conflict_check`。结果为 `CONFLICT` 或 `UNVERIFIED` 时，禁止写目标章节、回写 overview 或标“待确认”后继续。既有 `C` 只授权范围，不替代裁决。裁决后重读来源、目标并重新扫描，快照变化则本轮授权失效。

## 当前单元

一个目标章节 + 对应 overview 行块。批次确认书收口后，单元只摘录目标与路径，不重复公共六项。

## 写前：确认书

确认书必须承载公共六项，并追加来源、目标、映射、冲突策略、overview 回写策略和方案推荐。**确认书 = 写前意图澄清**。未获写前 `C`，不得写目标或回写 overview。

原始资料目录不是本技能输入；solutions、ideas、analysis、features、requirements 等资料先经 docs-extract 写入 overview。overview 仅可回写确认书允许的行。归档正文写入范围限于确认书、目标章节和这些 overview 行。依据见 [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。交接按 TODO 协议记录，不扩写实体或其他业务正文。

任何 `HARD`、`SEMANTIC` 或 `POSSIBLE` 冲突未闭合都禁止归档；用户明确认可影响也不能把待确认冲突写入目标或 overview。

涉及实体新增或结构化事实变化时，须先登记包含拟写章节锚点和目标实体的待办，并按 [实体交接](workflow.md#实体依赖与交接) 完成实体更新与引用重新核对。章节验收通过后才结清 delta。依赖未解除或 build 失败时，不写该单元章节、不清空其 overview delta。明确撤回须单独裁决；删除实体前须核实依赖并取得删除授权。

## 写入顺序与失败保护

1. 保留来源、目标与 overview 的读取版本；每次写入前核对待写文件及所用来源仍为已核验版本。若已有其他编辑，停下重新核对，不能覆盖。
2. 写目标章节；来源核对留在确认书，不写正文「来源身份」/证据段（ADR-001）。
3. 目标成功并通过局部检查后，才回写 overview；回写前再确认目标仍含本轮已验收内容。
4. 任一步失败：停止当前单元归档写入与推进，记录实际状态。目标已成功但 overview 失败仍为未收敛。
5. 仅可恢复本轮 overview 差异；恢复前核对文件仍等于本轮写后版本。存在后续编辑或无法证明版本时，保留现场并报告冲突。
6. 烤干收敛后停等下一动作。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 行内链接缺失或断链 | 列冲突并停问 |
| 来源/目标冲突无法消解 | 给推荐与数字选项 |
| 一次归档多个章节 | 拆成单元 |
| 清理第三列但未明确回写策略 | 补确认书字段 |
| 目标体例与来源结构明显不一致 | 停问；目标体例优先 |
| 实体结构化变化未交接 | 停交 docs-build；保留 delta |
| 直接要求从 solutions、ideas、analysis、features、requirements 等原始资料目录归档 | 停；先走 docs-extract 写入 overview |
