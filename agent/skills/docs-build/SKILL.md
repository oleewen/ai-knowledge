---
name: docs-build
description: >
  只基于 `{DOC_DIR}/knowledge/**` 的已归档事实，构建或同步五视角知识实体、视角 README 与 INDEX-GUIDE 实体导航块（`### 3.2` 段或 `docs-build:entity-index` 标记）。
  触发：/docs-build、knowledge 已归档后的实体构建、初始化知识实体、对齐实体 ID、docs-indexing 后的实体构建。
  分流：solutions/ideas/analysis/features/requirements 等原始资料 → docs-extract → overview → docs-archive；仅更新知识索引 → docs-indexing；严格 ontology 校验与查询 → docs-ontology。
  约束：参数向导；写前意图澄清与事实冲突门禁；须已落盘主 INDEX 与 `.docsconfig`；单视角批次当前单元；写前 C + 写后烤干后 C/M/G/S/F。
---

# docs-build

只基于 `{DOC_DIR}/knowledge/**` 的已归档事实写成每实体一个 `{ID}.md`，同步视角 README，再更新层根 INDEX 实体导航块（`### 3.2` 段或标记块）。脚本验结构与导航；实体提取由 Agent 完成。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 从 knowledge 已归档章节、实体和视角 README 构建/同步本层实体 | 读取 solutions、ideas、analysis、features、requirements 等原始资料目录（→ docs-extract / docs-archive） |
| 本层首次定义实体、视角 README、INDEX 实体导航块 | INDEX-GUIDE 地图重建（→ docs-indexing） |
| 实体 ID 对齐、预检/终检、archive 交接续写 | overview 提炼/归档（→ docs-extract / docs-archive） |
| 保留已有 ID；重命名须确认引用链 | 严格 ontology 校验与图查询（→ docs-ontology）；SDD；证据不足时补造父实体/关系/示例行 |

## 最短路径

1. [gates.md](references/gates.md) — 单元、写前路径、停点
2. [workflow.md](references/workflow.md) — 主线、会话选项、校验调用
3. [extraction-rules.md](references/extraction-rules.md) · [builtin-config.md](references/builtin-config.md) · [readme-fill-spec.md](references/readme-fill-spec.md) · [consolidation-spec.md](references/consolidation-spec.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标仓 `.docsconfig` → `{DOC_DIR}`、知识层；主 `{DOC_DIR}/INDEX-GUIDE.md` 须落盘，缺则转 `/docs-indexing`。业务事实输入只基于 `{DOC_DIR}/knowledge/**` 的已归档内容；未归档的 `knowledge/overview/**` 不是已确认事实，不得作为构建依据。会话选项见 workflow；已明确不重问。只写本层实体；`knowledge/**` 引用守治理与限定身份。未获写前 `C` 不写入。

## 产出

`{DOC_DIR}/knowledge/{视角}/…/{ID}.md`、视角 `README.md`、`{DOC_DIR}/INDEX-GUIDE.md` 实体导航块（`### 3.2` 或标记块）。模板：[entity-template](assets/entity-template.md)、[knowledge-index-template](assets/knowledge-index-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-extraction.sh" --entities-only --perspectives application
```

## 评测 / 脚本

运行时：`scripts/validate-extraction.sh` 等（Bash 5+）。维护：聚合 `--suite docs-build`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)；跑法 [evaluation.md](references/evaluation.md)。
