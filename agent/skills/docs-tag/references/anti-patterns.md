# docs-tag 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| overview 第三列知识提炼当 tag | [docs-extract](../../docs-extract/SKILL.md) |
| 全文术语/路径链式修订当 tag | [docs-revise](../../docs-revise/SKILL.md) |
| 九章 INDEX 重建当 tag | [docs-indexing](../../docs-indexing/SKILL.md) |
| Agent 代选候选写入 keywords/ignores | 展示候选后等用户分流 — [gates](gates.md) |
| 调用交互 `--phase 1` / `all` | 拆 `1-scan` → 选词 → `1-write` → … — [workflow](workflow.md) |
| 未收敛当前 overview 就开下一文件 | 单文件当前单元；等轻流程动作 |
| 把扫描失败当空候选续写 | 报告路径；修正可读性后再扫 — [gates](gates.md) |
