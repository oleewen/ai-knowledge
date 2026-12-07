---
name: okf-index
description: >
  为四层知识库建立文件级 OKF concept 校验、SQLite 全文/实体/关系索引与查询入口，且不生成 OKF bundle。
  触发：/okf-index、build / search / entity / neighbors / path / stats / validate；trust 为 search / entity 结果字段。
  分流：九章 INDEX-GUIDE → docs-indexing；OKF bundle 治理与校验 → docs-okf。
  约束：轻流程自有 workflow；索引固定写入 {DOC_DIR}/.knowledge-index/；不生成 bundle、目录入口专用产物或可视化产物。
---

# okf-index

为四层知识库建立文件级 OKF 校验与 SQLite 索引，提供查询入口。不生成 bundle。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 文件级 concept 分类、SQLite 全文/实体/关系索引、trust 计算、查询与校验 | OKF bundle 生成（→ docs-okf） |
| `build` / `search` / `entity` / `neighbors` / `path` / `stats` / `validate` | 九章 INDEX-GUIDE（→ docs-indexing） |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. [parameters.md](references/parameters.md) · [index-schema.md](references/index-schema.md) · [trust-score.md](references/trust-score.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`{DOC_DIR}`（知识库根）与可选 `--layer`；索引固定写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。不生成 OKF bundle、目录入口专用产物或可视化产物。

## 产出

`.knowledge-index/knowledge.sqlite3` 与查询 JSON；不生成 bundle 或目录入口专用产物、可视化产物。

```bash
python3 agent/skills/okf-index/scripts/okf-index build --doc-dir "$DOC_DIR"
```

## 评测 / 脚本

运行时 `scripts/okf-index`；聚合 `--suite okf-index`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
