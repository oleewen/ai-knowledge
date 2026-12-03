# sdx-domains 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 域架构写成七章方案 / 日期主题 ID | 已有 BD-ID + 总图/分域模板 |
| 总图和所有分域一次覆盖 | 确认的映射块或章节为当前段 — [gates](gates.md) |
| 缺 knowledge 就从需求补造实体 | 报告缺口；实体建设属独立任务 |
| 按文件名推断 BSD 层级或 PL 归属 | 核实实体关系；PL 保持纯 ID |
| 单解决方案交付包当域架构 | [sdx-solution](../../sdx-solution/SKILL.md) |
| 系统/应用需求分析当域架构 | [sdx-analysis](../../sdx-analysis/SKILL.md) |
| 借 `F` 重写已确认前文 | `F` 补齐剩余；明确重写走重开 |
| 脚本退出 0 就称业务完成 | 继续核对 [质量清单](quality-checklist.md) |
