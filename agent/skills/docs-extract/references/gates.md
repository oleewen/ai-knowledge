# docs-extract 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |
| [精简原则](../../../modules/core/writing/contracts/simplify.md) | 生成时精简与修订后 simplify 遍 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 写前事实冲突

执行[写入即事实与冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)。正式写入 overview 第三列前检查候选 A/U/D 与目标行、同层事实及直接引用实体：

- `HARD`：可读联邦内的身份或重复落盘冲突。
- `SEMANTIC`：同一概念、属性、关系或归属的不同值。
- `POSSIBLE`：标题、别名、关键词和同义词候选。

dry-run 可展示冲突分区，但不得把未决项写成已通过。直接引用或相关范围不可读时记 `UNVERIFIED`，不得改记为无冲突。正式写入的会话预览记录 `facts.conflict_check`；结果为 `CONFLICT` 或 `UNVERIFIED` 时禁止改第三列。裁决后重读来源与 overview，并重新执行冲突扫描。

## 当前单元

单个 `--overview` + 一批来源的命中段落及其 A/U/D 集合；dry-run 也属当前单元。来源可为 solutions、ideas、analysis、features、requirements 等原始资料目录，但写入目标只能是 overview 第三列。

## 写前追加字段

公共六项之外须明确：

- `--sources`：路径列表或内联文本及本批范围
- `--overview`：单个存在的目标路径
- 模式：正式写入或 `--dry-run`
- 关键词：已读附录格式、词表与筛选口径
- 来源核对：会话预览列来源位置与命中范围

参数齐全且可核实时，明确 dry-run 可直接预览，无需再索写前 `C`。正式写入须完成写前澄清并取得授权；同一范围/基线/策略的明确授权可沿用。缺目标或有效附录 → 停澄清，不暗建目标或猜词。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 实际范围扩大、来源权限不明、旧项冲突或大范围替换 | 展示影响与推荐方案，授权后再执行 |
| 来源、关键词、目标或写入策略变化 | 重新收口 |
| 新旧待归档项冲突 | 先确认 |
| 无命中 | 不得写业务内容 |
| 写入失败 | 停推进并如实报告部分状态 — [workflow.md](workflow.md#落盘与失败) |

只读预览不授予正式写入权限。

## 写后

默认必须烤干（含预览）。通过 [quality-checklist.md](quality-checklist.md) 后停等 `C/M/G/S/F`。未收敛不得扩批；写后 `C` ≠ 自动授权后续来源或另一 overview。
