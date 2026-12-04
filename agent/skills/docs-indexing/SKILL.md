---
name: docs-indexing
description: >
  创建或更新九章 INDEX-GUIDE.md 文档地图，支持全量、增量与文内时间锚点。
  触发：/docs-indexing、建索引、更新索引指南或仓库 Onboarding 地图。
  分流：实体提取及第四章视角导航 → docs-build；OKF 治理 frontmatter/校验 → docs-okf。
  约束：参数向导；写前意图澄清；完成锚点仅在指南成功后显式写入。
---

# docs-indexing

把已核实仓库内容整理成可导航的九章地图。当前单元 = 一个 `INDEX-GUIDE.md`（增量锚点同文件内）。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 全量/增量更新九章 `INDEX-GUIDE.md` 与文内完成锚点 | 实体提取与第四章视角导航（→ docs-build） |
| 候选枚举脚本辅助；Agent 读证与写正文 | OKF 治理 frontmatter/校验（→ docs-okf） |
| 原样保留 `docs-build:entity-index` 块 | 自动改写实体、overview、SDD、README、AGENTS |

`scripts/indexing.sh` 只枚举候选与统计，不读正文、不算 Git 增量集合。不生成独立 `INDEXING-LOG.md` 或 `changelogs/`。

## 最短路径

1. [gates.md](references/gates.md) — 写前/写后停点
2. [workflow.md](references/workflow.md) — 主线与脚本调用
3. [parameters.md](references/parameters.md) · [scan-spec.md](references/scan-spec.md) · [nine-chapter-spec.md](references/nine-chapter-spec.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口 `mode/depth/output/since` 与扫描范围；已明确参数不重问。incremental 无有效基线 → 按 parameters 让用户选 full / 补 since / 中止。仅已读内容可写成已核实事实；阅读缺口进第八章。

## 产出

目标仓仓库根相对路径上的 `INDEX-GUIDE.md`（含文内锚点）。新建用 [模板](assets/index-guide-template.md)。脚本调用见 [workflow.md](references/workflow.md#2-收集证据)。

## 评测 / 脚本

运行时：`scripts/indexing.sh` 等。维护：聚合 `--suite docs-indexing`（`tests/test_run_suite.sh`：cases + unittest）。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../layouts/skills/skill-md.md)。
