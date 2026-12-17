# docs-build 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 写前事实冲突

执行[写入即事实与冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)。实体写入前只基于 `{DOC_DIR}/knowledge/**` 已归档事实扫描：

- `HARD`：当前可读联邦全范围的身份、完整身份、层级身份和重复落盘。
- `SEMANTIC`：目标层、直接引用实体、同视角相邻实体、章节与对应 overview 的定义、属性、关系和归属。
- `POSSIBLE`：目标层及相邻视角的标题、别名、关键词和同义词候选。

门禁记录写入当前确认书；开启 `extraction_report.md` 时同步记录。 `facts.conflict_check` 为 `CONFLICT` 或 `UNVERIFIED` 时不得写实体。写前 `C` 只授权范围，不替代冲突裁决。裁决后重读 knowledge 依据、目标并重新扫描；快照变化则门禁失效。

## 当前单元

一个视角批次、路径组或实体集合。前置：可用主 INDEX、已解析 DOC_DIR/知识层、knowledge 中已有已归档事实、明确批次与提取策略。未归档 overview 或仅有原始资料目录时不得构建实体。

## 写前追加字段

公共六项之外：

- 范围：本轮视角、knowledge 依据、预计新增/变更 ID；重命名另列全部引用影响
- 第 6 项路径：仓库根相对 `{DOC_DIR}/knowledge/{视角}/…/{ID}.md`、视角 `README.md`、可选报告，以及 **`{DOC_DIR}/INDEX-GUIDE.md` 实体导航块（`### 3.2` 或 `docs-build:entity-index` 标记）**（INDEX 不在 knowledge 内）

未获写前 `C` 不写。扩大范围、改 ID 或改变重建策略须重新澄清。参数变化、跨批次依赖或多种修复方案 → 先给结论、推荐与数字选项。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 主 INDEX 缺失、输出路径不明或层职责冲突 | 停；缺 Index → `/docs-indexing` |
| 实体/README 预检失败 | 先修当前单元；不归并导航 |
| 终检失败 | 不推进下一批 |
| 校验失败或路径/语义不明 | 保留已写内容与失败清单；不用批量覆盖/删除消错 |
| 只有原始资料、knowledge 无已归档事实 | 停；先走 docs-extract → overview → docs-archive，再运行 docs-build |
| 扩大范围 / 改 ID / 改重建策略 | 重新澄清并取得写前 C |

脚本通过不能替代关系语义与证据核验。收敛后给 `C/M/G/S/F` 并停等；`S` 按 docs 语义族暂存当前单元。
