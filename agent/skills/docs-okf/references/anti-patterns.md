# docs-okf 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 把 `/okf-index` 当独立 Skill 调用 | 已删除；使用 `/docs-okf` 的 refresh / validate / build / query 模式 |
| 知识索引指南重建当 OKF | [docs-indexing](../../docs-indexing/SKILL.md) |
| 实体提取 / 实体导航当 OKF | [docs-build](../../docs-build/SKILL.md) |
| 要求 docs-okf 生成或刷新 `index.md` / `viz.html` | 已删除；本技能不再维护目录入口专用产物或可视化 |
| 配置缺失仍猜路径或回退仓库 `agent/` | 硬停 — [path-resolution](path-resolution.md) |
| 用 `BUNDLE` / `DOCS_DIR` 覆盖 knowledge | 不支持环境变量；只使用 `--knowledge` |
| 为补 `KNOWLEDGE_TYPE` 重装 knowledge | 定向修订 `.docsconfig`；重装会重置文档树 |
| 把 bootstrap / relocate 当日常 refresh | 历史/一次性工具，不自动执行 — [scripts](scripts.md) |
| dry-run、退出 0 或局部校验宣称全量合规 | 分项报告；未覆盖标未执行 — [workflow](workflow.md) |
| 要求 `okf-index` 生成 bundle | 它只写 `.knowledge-index` 派生索引 |
| 直接运行 `okf-index build` 却期待 AGENTS / INDEX-GUIDE 被同步 | 用户入口用 `okf-build.sh`；内部 build 只写 SQLite |
| 让 docs-okf 重写整份 INDEX-GUIDE 或 AGENTS | 只维护 `okf` 与 `docs-okf:agents` 标记块；正文所有权分别属 docs-indexing 与 docs-agent |
| 把 INDEX-GUIDE 实体导航块当完整实体清单 | 实体 ID 对照各视角 README 实体台账 |
| 把 SQLite 或 `okf` 状态块当事实源 | 只做定位与佐证；事实回读 Markdown |
| 引入 grilling / 单元推进环 | 本技能轻运维；无单元循环 |
