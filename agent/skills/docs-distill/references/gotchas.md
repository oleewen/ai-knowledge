# docs-distill 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；停点见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 把 application overview 当蒸馏目标 | 走 docs-extract / docs-archive；本技能仅 system\|solution\|company |
| DOC_DIR 与知识层混淆 | `DOC_DIR` = 实际目录；层只接受三值 — [workflow](workflow.md) |
| 边选错（应用→solution 等） | 应用槽位→system，系统槽位→solution，方案槽位→company |
| dry-run 时契约未闭合仍预览 | 职责/粒度须先落盘；未闭合不得预览 |
| 槽位缺/空/无 README 仍写 | 停；先补联邦挂载；不从源仓直读绕过 — [docs-link](../../docs-link/SKILL.md) |
| 仍用 `--since`/`--full` 或写 DISTILL-LOG | 拒绝；唯一模式为全量 |
| 新建只改文件名未改标题 | 同步替换 `# {NAME} 架构概览` |
| 第三列塞类名/OpenAPI/DDL | 按目标层表行提炼能力摘要 — [federation-spec](federation-spec.md) |
| 未收敛就切下一源 | 单 overview 当前单元；等 `C/M/G/S/F` |
