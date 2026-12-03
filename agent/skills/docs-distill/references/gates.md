# docs-distill 推进协议（binding）

共享契约：

- [intent-clarify.md](../../../references/intent-clarify.md)：写前六项澄清
- [unit-cycle-protocol.md](../../../references/unit-cycle-protocol.md)：`C/M/G/S/F`、单元推进与重开
- [grilling-skill.md](../../../references/grilling-skill.md)：写后烤干
- [simplify-principles.md](../../../references/simplify-principles.md)：精简原则

误用见 [anti-patterns.md](anti-patterns.md)。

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

先给结论、推荐与数字选项：

- 创建或替换影响超出已确认范围，或与旧待归档项冲突
- 槽位缺失、为空、挂载失效或缺 README
- 职责/粒度契约缺失、模糊或双边冲突
- 目标层与槽位内容冲突且无法按既有规则消解

职责/粒度未闭合时必须先落盘契约；在此之前不得 dry-run。

## 原子性

- 业务写入限目标 overview 第三列；新建允许从模板复制并替换 `{NAME}`。不扩写业务正文。
- `--dry-run` 不写 overview。不写 `DISTILL-LOG` 或全量运行史；不接受 `--since` / `--full`。
- 写前保存读取版本；替换前复核并发。部分失败报告实际状态并停推；恢复只限可证明未被后续修改的本轮差异。
- 槽位前置不满足就停，不用源仓直读绕过。写入或预览后必须烤干；未收敛不得宣称完成。
