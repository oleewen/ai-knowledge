# okf-index 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 九章 INDEX-GUIDE 重建当 okf-index | [docs-indexing](../../docs-indexing/SKILL.md) |
| OKF bundle 治理/校验当 okf-index | [docs-okf](../../docs-okf/SKILL.md) |
| 要求 okf-index 生成 bundle / `index.md` / `viz.html` | 已删除；本技能不生成 bundle 或目录入口专用产物 |
| 用 `id` 作全局主键 | 主键 `layer:path`，`id` 仅用户可见身份 |
| 跳过官方 validator error 续跑 | 阻断 — [gates.md](gates.md) |
| 在 workflow / 参数 / trust 入口复制 SQLite schema 或 trust 公式 | 只链 [OKF 文件级索引规范](../../../semantics/schema/okf-index.md) |
