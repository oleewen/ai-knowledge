# docs-build 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 将实体构建等同知识索引指南重建 | [docs-indexing](../../docs-indexing/SKILL.md)；本技能只写实体导航块 |
| 把所有规则与 meta 一次全读 | 按当前层、视角、错误类型加载 — [workflow](workflow.md) |
| 将脚本成功当作实体事实已核实 | 继续证据与关系语义审查 — [quality-checklist](quality-checklist.md) |
| 用重提覆盖人工正文、用删除修复冲突 | 保留有效内容，按 [builtin-config](builtin-config.md) 收口 |
| 将写前澄清称为 grilling | 写前确认范围，写后烤干 — [gates](gates.md) |
| overview / 归档当实体构建 | [docs-extract](../../docs-extract/SKILL.md) / [docs-archive](../../docs-archive/SKILL.md) |
| 直接读取 solutions、ideas、analysis、features、requirements 等原始资料目录建实体 | 先走 docs-extract → overview → docs-archive → knowledge 已归档章节，再交 docs-build |
| 要求维护 `index.md` 目录入口 | 已删除；使用 README 作为目录入口 |
