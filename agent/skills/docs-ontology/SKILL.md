---
name: docs-ontology
description: >
  从四层知识库 SSOT 的内嵌 JSON 块派生 RDF(S) 词汇与 SHACL shapes，并用 pyshacl 校验实体 ABox。
  触发：/docs-ontology、ontology generate、ontology validate。
  分流：文件级索引/查询/trust → docs-okf；实体提取与构建 → docs-build。
  约束：Markdown 唯一事实源；TBox 产物进 agent/semantics/schema/ontology/；按视角分阶段校验；无 OWL 推理。
---

# docs-ontology

从 `glossary.md` / `relations.md` / `governance.md` / `perspective-meta.md` 四个 SSOT 的机器可读 JSON 块，派生 `vocabulary.ttl` + `shapes.ttl`，再用 pyshacl 校验实体。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 解析 4 个 SSOT 的 `<!-- ai-knowledge:schema:* -->` JSON 块 | 维护 SSOT 散文（→ 各 SSOT 归属） |
| 生成 TBox：`agent/semantics/schema/ontology/{vocabulary,shapes}.ttl` | 文件级 SQLite 索引 / 检索 / trust（→ docs-okf） |
| ABox 序列化 + pyshacl 校验（按视角分阶段） | 实体正文提取与五视角构建（→ docs-build） |
| 正向（必填/可选/边）与否定（禁则）约束 | OWL 推理 / SPARQL 端点（明确不做） |
| 校验结果 `PASS` / `FAIL` / `NOT_RUN` | 把 ontology 当第二事实源 |

## 最短路径

1. [gates.md](references/gates.md) — 配置、写入、失败停点
2. [workflow.md](references/workflow.md) — generate / validate 主线
3. [gotchas.md](references/gotchas.md) — 症状与处置
4. [requirements.txt](scripts/requirements.txt) — 运行时依赖

## 最少输入 / 风险约束

- 读取目标仓 4 个 SSOT 的 schema 标记块；缺任一 → 停，不猜。
- Markdown 是唯一事实源；`vocabulary.ttl` / `shapes.ttl` 可随时重建，不手改。
- 运行时：Python 3 + `rdflib==7.6.0` + `pyshacl==0.40.2` + `pyparsing==2.4.7` + `PyYAML`。安装：`bash scripts/install-deps.sh`（或 `python3 -m pip install -r scripts/requirements.txt`）。pyparsing 固定 2.4.7（rdflib 7.6.0 的 shim 在 3.x 下报 `DelimitedList` 缺失）。
- 全视角校验：`business/product/application/technical/data` 逐视角生成 `targetClass`；可单视角或全量运行。
- 禁则经 `sh:not` 表达；`cardinality` 经 `sh:minCount/sh:maxCount`；跨层回写禁则经 SHACL SPARQL；`upper_no_lower_entity`（正文点名下层）留文本层，未进 shapes。

## 产出

- `agent/semantics/schema/ontology/vocabulary.ttl`：31 类 + 6 组关系动词 + 5 视角 + 4 层（含 BSD-L1/2/3 子类）。
- `agent/semantics/schema/ontology/shapes.ttl`：33 个 NodeShape（required/optional/forbidden）。
- 校验报告：`conforms` 与违例清单（Focus Node / Source Shape / Message）。

## 命令映射

```bash
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/generate.py" [--perspective data]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/validate.py"
```

## 评测 / 脚本

运行时：`scripts/generate.py`、`scripts/validate.py`、`scripts/requirements.txt`。聚合 `--suite docs-ontology`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
