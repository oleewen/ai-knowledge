# docs-extract 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 联邦槽位全量上行当 extract | [docs-distill](../../docs-distill/SKILL.md) |
| 已有 overview delta 归档当 extract | [docs-archive](../../docs-archive/SKILL.md) |
| 用标题猜关键词、为命中自动改附录 | 按 [extract-spec](extract-spec.md) 查有效附录，缺失先澄清 |
| 用旧第三列证明「知识正文已覆盖」 | 读取行链接对应的知识正文 |
| 新 delta 覆盖无关旧项，或无命中写 `—` | 保留待归档内容，只处理已确认变更 |
| 来源没提到旧知识就写 `[D]` | 先取得废止依据或用户确认 |
| dry-run 改文件或声称已归档 | 只输出 [workflow](workflow.md) 定义的预览 |
| 从 solutions、ideas、analysis、features、requirements 等原始资料目录直接建 knowledge 实体 | 先提炼到 overview，再由 [docs-archive](../../docs-archive/SKILL.md) 归档到 knowledge 章节；实体交 [docs-build](../../docs-build/SKILL.md) |
| 宣称执行了 `/docs-extract` shell 命令 | Slash 是会话入口；不得虚构脚本执行证据 |
