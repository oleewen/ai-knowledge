# docs-okf 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 九章 INDEX-GUIDE 重建当 OKF | [docs-indexing](../../docs-indexing/SKILL.md) |
| 实体提取 / 第四章导航当 OKF | [docs-build](../../docs-build/SKILL.md) |
| 要求 docs-okf 生成或刷新 `index.md` / `viz.html` | 已删除；本技能不再维护目录入口专用产物或可视化 |
| 配置缺失仍猜路径或回退仓库 `agent/` | 硬停 — [path-resolution](path-resolution.md) |
| 为补 `KNOWLEDGE_TYPE` 重装 knowledge | 定向修订 `.docsconfig`；重装会重置文档树 |
| 把 bootstrap / relocate 当日常 refresh | 历史/一次性工具，不自动执行 — [scripts](scripts.md) |
| dry-run、退出 0 或局部校验宣称全量合规 | 分项报告；未覆盖标未执行 — [workflow](workflow.md) |
| 引入 grilling / 单元推进环 | 本技能轻运维；无单元循环 |
