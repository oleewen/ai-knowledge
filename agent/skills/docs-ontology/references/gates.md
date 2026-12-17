# docs-ontology 推进协议（binding）

轻流程自有 workflow：无单元循环、无强制 `C/M/G/S/F`。参数收口后执行；失败即停。误用见 [gotchas.md](gotchas.md)。

## 执行前

- 确认工作目录是本仓根（含 `agent/modules/knowledge/ontology/model/`）。
- 读取 `agent/modules/knowledge/ontology/model/schemas/schema.json`；缺失或自校验失败 → 停，不猜。
- 确认 Python 3 与 `rdflib` / `pyshacl` / `owlrl` / `pyparsing==2.4.7` / `PyYAML==6.0` 可导入；缺依赖 → 停并退出 `2`，按 [requirements.txt](../scripts/requirements.txt) 安装。`--json` 时须输出六键 `DEPENDENCY_MISSING` envelope；无 `--json` 时输出简短文本错误。
- 明确校验范围（单视角或全视角）；未指定即 `data`。
- 明确命令族：`validate` 不读取 SQLite；`build` 原子重建 SQLite；`search/entity/neighbors/path/stats/sparql` 只读默认 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。
- SPARQL 必须先经 RDFLib parser/algebra 白名单校验，再执行本地只读 SP2；拒绝项不得进入 Dataset 求值。
- `--db-path` 仅允许用于测试或隔离验证；不得把临时路径当作正式契约。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| schema.json 缺失或自校验失败 | 停；不生成空 ontology |
| `schema.json` 解析、meta-schema 或语义校验失败 | 停；报 schema 路径与错误，不跳过 |
| `rdflib` / `pyshacl` 导入失败 | 停；不手写校验替代 pyshacl |
| `pyparsing` 3.x 导致 `DelimitedList` 错误 | 停；固定 `pyparsing==2.4.7` |
| pyshacl `conforms=False` | 报告违例；不得降为 warning 或宣称通过 |
| 未覆盖视角 | 标 `NOT_RUN`；不得当作通过 |
| 元级禁则 | `no_cross_layer_writeback` 用 SHACL SPARQL；`upper_no_lower_entity` 未进 shapes，须标「文本层未覆盖」 |
| 要求 OWL 引擎缺失/版本不符 | 停；返回 `NOT_RUN`，不得跳过 inferred graph |
| 查询库缺失 / 未构建 | 停；先执行 `build`，不得用 Markdown 猜测或 `LIKE` 临时替代 |
| 身份命中多个候选 | 返回 `AMBIGUOUS`（退出 `3`）；给出候选，不选择第一个 |
| 仅未解析联邦/图节点 | 返回 `UNVERIFIED`（退出 `2`）；不得伪装本地实体 |
| 要求补写 `INDEX-GUIDE.md` / 根 `AGENTS.md` | 停；`docs-ontology` 只报告，不补写；交对应文档技能 |
| 要求 SPARQL 端点 / 更新 / Graph Store Protocol | 停；本入口只提供本地只读 SP2，不提供端点、更新或 GSP |

## 查询门禁

- 身份顺序只能是 `node_key` → `id` → 兼容模式 `id`；不得倒序或按路径相似度猜测。
- `neighbors` 深度必须为 `1..3`，方向仅 `in/out/both`；`path` 深度 `1..3` 且只沿正向显式边。
- FTS 只允许白名单章节，按 BM25 排序；不得把 README、AGENTS、TODO 或隐藏路径纳入检索。
- `stats` 只查 SQLite 计数，不加载 RDF Dataset。
- `sparql` 只允许 BGP、`SELECT` / `ASK` / `CONSTRUCT`、`GRAPH`、`ORDER` / `LIMIT`；`FILTER` / `OPTIONAL` / `UNION` / `MINUS` / `FROM` / `FROM NAMED` / 属性路径 / 聚合 / `SERVICE` / `UPDATE` / Graph Store Protocol / `OFFSET` / `BIND` / `DISTINCT` / `REDUCED` / `VALUES` / `ORDER EXPRESSION` / 子查询 `SUBQUERY` 必须在求值前（含加载数据库前）拒绝；`SUBQUERY` 属于已发布能力矩阵的 unsupported 项。
- SPARQL 资源上限固定为 `max_rows=1000`、`max_scan=100000`、`timeout_seconds=5`；超限返回 `UNSUPPORTED`/退出 `3`，不得保留部分 rows 或 triples。
- `--json` 顶层键固定：`status` / `command` / `query` / `results` / `coverage` / `errors`；列表必须确定性排序。非 JSON 的 `neighbors/path` 必须渲染结构化节点、边和路径约束；每条边还须渲染 provenance 来源 `path:line_start-line_end`，可获知时附 `source_id`、图与 origin。

## 写后

摘要列：生成产物路径、`--perspective` 范围（`build` 恒为全量五个视角）、pyshacl `conforms`、违例清单、未覆盖视角与未纳入 shapes 的禁则；若执行 `build`，再列 SQLite 路径、build ID、各图计数与 FTS 状态；若执行 `sparql`，再列查询类型、扫描计数、行数/布尔值/构造三元组数与能力拒绝原因。`generate` 只写 TBox，不写知识正文。SQLite 不写回 Markdown，不补写 `INDEX-GUIDE.md` / `AGENTS.md`。dry-run 标「仅预览」。
