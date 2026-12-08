---
name: docs-extract
description: >
  从 solutions、ideas、analysis、features、requirements 等原始资料目录、文件或内联文本提炼未覆盖知识，预览或写入四层 overview 第三列。
  触发：/docs-extract、从原始资料提炼 overview、按关键词筛选新 delta。
  分流：联邦槽位全量上行 → docs-distill；已有 overview delta 归档 → docs-archive；knowledge 已归档后的实体构建 → docs-build。
  约束：参数向导；写前意图澄清与事实冲突门禁；单 overview + 一批来源；写前 C（dry-run 可直预览）+ 写后烤干后 C/M/G/S/F。
---

# docs-extract

将原始资料中命中目标关键词、且知识正文尚未覆盖的要点，作为 A/U/D delta 写入第三列。`--sources` 等为会话参数，不是 shell 程序。原始资料目录只进入 overview，不直接建实体；实体构建在 docs-archive 完成后交 docs-build。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 非槽位原始资料 → overview 第三列 A/U/D；dry-run 预览 | 联邦槽位全量上行（→ docs-distill） |
| `solutions/`、`ideas/`、`analysis/`、`features/`、`requirements/` 等原始资料目录只在本技能读取 | 直接生成 knowledge 实体文件（→ 先 docs-archive，再 docs-build）；改知识正文 |
| 按目标关键词附录筛选；去重基准为链接指向的知识正文 | 已有 delta 归档（→ docs-archive）；改附录词表 |
| 引用边界核对；会话预览列来源位置 | 索引重建、SDD 终稿；虚构 `/docs-extract` shell 执行 |

## 最短路径

1. [gates.md](references/gates.md) — 单元、写前追加字段、停点
2. [workflow.md](references/workflow.md) — 主线、dry-run、落盘与失败
3. [extract-spec.md](references/extract-spec.md) · [core-concepts.md](references/core-concepts.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口 `--sources`、`--overview`（已存在单个 overview）、关键词附录与是否 `--dry-run`。缺目标或有效附录 → 停澄清，不暗建/猜词。正式写入须写前 `C`；明确 dry-run 可直接只读预览。业务写入只改本轮命中行第三列；不得直接建实体或改 knowledge 章节。

## 产出

目标 overview 第三列 delta（或 dry-run 三分区预览）。无独立脚本；会话示例见 [workflow.md](references/workflow.md#命令示例)。

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；夹具 `tests/fixtures/`；跑法 [evaluation.md](references/evaluation.md)。无运行时 scripts；无聚合脚本套件。
