# docs-distill 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |
| [精简原则](../../../modules/core/writing/contracts/simplify.md) | `S` 动作时的精简口径 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 写前事实冲突

执行[写入即事实与冲突门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)。全量比对时单列冲突分区，检查新增事实与目标 overview 同层表行、直接引用实体和相邻视角：

- `HARD`：可读联邦内的身份或重复落盘冲突。
- `SEMANTIC`：定义、属性、关系、归属或层级不同值。
- `POSSIBLE`：标题、别名、关键词和同义词候选。

同概念不同值记 `SEMANTIC`；相关范围不可读记 `UNVERIFIED`，不得改记为无冲突。会话预览或确认材料记录 `facts.conflict_check`。结果为 `CONFLICT` 或 `UNVERIFIED` 时不得更新 overview。裁决后重读槽位、目标 overview 并重新扫描；快照变化则门禁失效。

## 当前单元

一个 `{NAME}-overview.md` + 一次全量范围。收敛前不得自动切换另一源或另一边。

## 写前追加字段

公共六项之外须含：

- `DOC_DIR`、知识层、`--name`、源槽位和目标 overview
- 正式写入或 `--dry-run`
- overview 新建还是更新
- 职责、表行粒度、跨层收束摘要及其契约锚点
- 来源核对留在会话预览/确认材料

明确只读请求在契约齐备时直接预览；正式写入须核对写前授权，同范围有效授权不重复索要。预览不授予正式写入权限。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 创建或替换影响超出已确认范围，或与旧待归档项冲突 | 给结论、推荐与数字选项 |
| 槽位缺失、为空、挂载失效或缺 README | 停；先 [docs-link](../../docs-link/SKILL.md)；不直读源仓绕过 |
| 职责/粒度契约缺失、模糊或双边冲突 | 硬停；先落盘契约，此前不得 dry-run |
| 目标层与槽位内容冲突且无法按既有规则消解 | 给选项；未决不得写入 |

## 原子性

- 业务写入限目标 overview 第三列；新建允许从模板复制并替换 `{NAME}`。不扩写业务正文。
- `--dry-run` 不写 overview。不写 `DISTILL-LOG` 或全量运行史；不接受 `--since` / `--full`。
- 写前保存读取版本；替换前复核并发。部分失败报告实际状态并停推；恢复只限可证明未被后续修改的本轮差异。
- 槽位前置不满足就停，不用源仓直读绕过。写入或预览后必须烤干；未收敛不得宣称完成。
