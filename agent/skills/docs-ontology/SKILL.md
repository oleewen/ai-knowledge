---
name: docs-ontology
description: >
  从 `agent/semantics/ontology/schema.json` 派生 RDF(S) 词汇与 SHACL shapes，构建严格 SQLite 四元组/FTS 索引，并统一校验、图查询、trust 对照与 schema 派生。
  触发：/docs-ontology、ontology generate/validate/build、graph/query/trust/schema，以及 build/search/entity/neighbors/path/stats/sparql。
  分流：Markdown 文件级 OKF 兼容入口 → docs-okf；实体提取与五视角构建 → docs-build；导航写入 → docs-indexing/docs-build。
  约束：Markdown 唯一事实源；TBox 产物进 agent/semantics/schema/ontology/；SHACL 先于 OWL-RL；查询索引可删除重建。
---

# docs-ontology

> **权威状态**：`docs-ontology` 是严格 ontology 校验、SQLite 构建、图查询与 trust 对照的新权威。`docs-okf` 在兼容窗口内保持 legacy/reference；不得从 docs-ontology 回写根 `INDEX-GUIDE.md` 或 `AGENTS.md`。影子对照必须在独立临时仓库运行，identity / relation / FTS / trust 差异阻断 retirement。

从 `agent/semantics/ontology/schema.json` 派生 `vocabulary.ttl` + `shapes.ttl`，校验实体 ABox，并构建可删除重建的严格 SQLite 查询索引。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 读取并自校验 `agent/semantics/ontology/schema.json` | 维护人类语义散文（→ 各语义 SSOT 归属） |
| 生成 TBox：`agent/semantics/schema/ontology/{vocabulary,shapes}.ttl` | 实体正文提取与五视角构建（→ docs-build） |
| ABox 序列化 + pyshacl 校验（按视角分阶段） | 把 SQLite 当第二事实源或反向写回 Markdown |
| OWL-RL inferred graph、不可约 provenance、closure recheck | 自动修补 `INDEX-GUIDE.md` / `AGENTS.md` |
| 严格 term/quad、来源、章节 FTS、原子 SQLite 构建 | 文件级 OKF concept 治理（→ legacy docs-okf） |
| `scripts/ontology/shadow.py` 的隔离影子对照与阻断分类 | 在影子运行中改写真实索引、导航或 Markdown 事实源 |
| 统一 CLI：`build` / `validate` / `search` / `entity` / `neighbors` / `path` / `stats` / `sparql` | SPARQL 仅支持本地只读 SP2；不提供端点、更新或 Graph Store Protocol |
| `schema init`：从 `agent/ontology/schema-template.json` 初始化 `{DOC_DIR}/ontology/schema.json` | 不覆盖已有领域 schema；默认 dry-run |
| 校验状态与查询状态、稳定 JSON/退出码 | 用索引存在替代 Markdown 事实核实 |

## 最短路径

1. [acceptance.md](references/acceptance.md) — 8 命令、状态/退出码、失败注入与退役门禁验收矩阵
2. [gates.md](references/gates.md) — 配置、写入、查询与失败停点
3. [workflow.md](references/workflow.md) — generate / validate / build / query 主线
4. [gotchas.md](references/gotchas.md) — 症状与处置
5. [index-schema.md](references/index-schema.md) — 严格表、命名图、来源与 FTS 契约
6. [shadow.py](scripts/ontology/shadow.py) — docs-okf ↔ docs-ontology 隔离影子对照
7. [requirements.txt](scripts/requirements.txt) — 运行时依赖

## 最少输入 / 风险约束

- 读取目标仓 `agent/semantics/ontology/schema.json`；缺失或自校验失败 → 停，不猜。
- 选定实体集为空时返回 `NOT_RUN`（退出码 `2`）；零实体不得作为 `PASS`。
- Markdown 是唯一事实源；`vocabulary.ttl` / `shapes.ttl` / SQLite 均可随时重建，不手改。
- 默认查询库：`{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。`--db-path` 只用于测试、影子对照或隔离验证，不改变默认契约。
- `validate` 始终从 Markdown + `schema.json` 重建图；删除 SQLite 不改变校验结论。`search/entity/neighbors/path/stats/sparql` 只读该派生索引。
- 运行时：Python 3 + `rdflib==7.6.0` + `pyshacl==0.40.2` + `owlrl==7.6.2` + `pyparsing==2.4.7` + `PyYAML==6.0`。安装：`bash scripts/install-deps.sh`。
- 全视角校验：`business/product/application/technical/data` 逐视角生成 `targetClass`；可单视角或全量运行。
- 身份解析顺序固定为 `node_key` → `full_id` → 兼容模式 `id`。命中多个候选返回 `AMBIGUOUS`；零候选返回 `NOT_FOUND`；仅存在于未解析联邦/图中但缺少本地核实数据返回 `UNVERIFIED`。
- 兼容 `id` 仅在迁移兼容模式启用时查询；CLI 用 `--no-legacy-compatibility` 显式关闭，避免短 ID 跨宿主误合并。
- 任一运行依赖缺失时，统一 CLI 在导入 RDF 栈前停止，退出 `2`；带 `--json` 时输出六键 JSON：`NOT_RUN`、`DEPENDENCY_MISSING`，否则输出简短文本错误。
- `search --limit` 必须为正整数；非正值为用法错误（`UNSUPPORTED`/退出 `3`）。
- `sparql` 仅允许 BGP、`SELECT` / `ASK` / `CONSTRUCT`、`GRAPH`、`ORDER` / `LIMIT`；默认上限 `max_rows=1000`、`max_scan=100000`、`timeout_seconds=5`。
- `FILTER` / `OPTIONAL` / `UNION` / `MINUS` / `FROM` / `FROM NAMED` / 属性路径 / 聚合 / `SERVICE` / `UPDATE` / Graph Store Protocol / `OFFSET` / `BIND` / `DISTINCT` / `REDUCED` / `VALUES` / `ORDER EXPRESSION` / 子查询 `SUBQUERY` 必须在执行前（含读库前）拒绝，返回 `UNSUPPORTED`（退出 `3`），不得返回部分结果。
- `neighbors` 深度 `1..3`，方向 `in/out/both`；`path` 只沿正向显式边，最大深度 `1..3`，两者均须去重并防止环。
- FTS 只检索白名单：`{DOC_DIR}/knowledge/**/*.md`、`{DOC_DIR}/DESIGN.md`、`{DOC_DIR}/INDEX-GUIDE.md`；使用 FTS5 trigram + BM25，不以 `LIKE` 静默回退。
- `docs-ontology` 永不直接补写 `INDEX-GUIDE.md` 或根 `AGENTS.md`；这些文件仅由对应文档技能维护。
- Phase 5 退役同时受 `blocked_by_consumer_todos` 与 `shadow_blocking_differences` 阻断；fixture 通过不等于全仓证据闭环，删除动作需独立审批。

## 产出

- `agent/semantics/schema/ontology/vocabulary.ttl`：schema 派生词汇与关系谓词。
- `agent/semantics/schema/ontology/shapes.ttl`：按视角启用的 SHACL NodeShape。
- `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`：四命名图、来源、章节 FTS、推理 provenance。
- 校验报告：六态状态、违例清单与退出码。
- `--json` 查询结果：稳定顶层键 `status` / `command` / `query` / `results` / `coverage` / `errors`。`neighbors` 的 `results[0]` 含 nodes/edges/depth/direction；`path` 含 found/path/nodes/edges/max_depth/forward/cycle_safe；`sparql` 含 type/variables/limit/scan_count 及 rows、boolean 或 triples。

## 命令映射

```bash
# TBox 派生
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/generate.py" [--perspective data]

# 统一入口（含本地只读 SPARQL SP2）
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" validate [--docs-dir DIR] [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" build [--docs-dir DIR] [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" search "词" [--limit 10] [--type TYPE] [--tag TAG] [--full] [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" entity IDENTITY [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" neighbors IDENTITY [--depth 1..3] [--direction in|out|both] [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" path SOURCE TARGET [--depth 1..3] [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" stats [--json]
python3 "${AGENT_DIR}/skills/docs-ontology/scripts/knowledge_ontology.py" sparql --query "SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 10" --json
```

`--db-path PATH` 仅用于测试或影子隔离。旧入口 `generate.py` / `validate.py` 保留兼容；新自动化优先使用 `knowledge_ontology.py`。

## JSON 与退出码

| 状态 | 退出码 |
| --- | ---: |
| `PASS` / `NOT_APPLICABLE` / `LAYER_CROSS` | `0` |
| `FAIL` / `NOT_FOUND` | `1` |
| `UNVERIFIED` / `NOT_RUN` | `2` |
| `AMBIGUOUS` / `UNSUPPORTED` / 用法错误 | `3` |

`--json` 始终输出一个无 ANSI 控制码的稳定对象；顶层键顺序固定为 `status`、`command`、`query`、`results`、`coverage`、`errors`。SPARQL 解析或能力拒绝也保留原始 `query` 与 `unsupported`，结果为空，不执行查询。列表按路径、行号、身份或图/边键确定性排序。实体结果包含路径、标题路径、行范围、`full_id`、trust 与可获知的 provenance。非 JSON 模式输出文本摘要；`neighbors` / `path` 必须列出深度、方向、路径约束、节点与边。每条边必须下钻 provenance，至少输出 `path:line_start-line_end`，并可获知时附 `source_id`、图与 origin。

## 评测 / 脚本

运行时：`scripts/generate.py`、`scripts/validate.py`、`scripts/knowledge_ontology.py`、`scripts/requirements.txt`。验收：`python3 -B -m unittest discover -s agent/skills/docs-ontology/tests -p 'test_acceptance.py' -v`；全量：`python3 -B -m unittest discover -s agent/skills/docs-ontology/tests -p 'test_*.py' -v`。聚合测试：`/opt/homebrew/opt/bash/bin/bash agent/scripts/tests/run.sh --suite docs-ontology`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
