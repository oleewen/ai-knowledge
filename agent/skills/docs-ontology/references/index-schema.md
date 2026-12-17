# docs-ontology 严格索引 Schema

`docs-ontology` 的派生索引固定写入：

```text
{DOC_DIR}/.knowledge-index/knowledge.sqlite3
```

Markdown 与 `agent/modules/knowledge/ontology/model/schemas/schema.json` 是事实源；SQLite 只服务图查询、章节检索和构建佐证。索引可删除重建，不得反写 Markdown。

## 1. 表

| 表 | 职责 |
| --- | --- |
| `terms` | RDF term：`iri` / `literal` / `blank`，含 datatype 与 language |
| `quads` | 四元组与主来源；主来源保留在 `source_id` |
| `graphs` | 五个命名图 IRI 与短名 |
| `sources` | 文档路径、标题路径、行范围、`id`、文件/行/来源 hash |
| `builds` | build、schema hash、来源 hash、解析器版本、时间与状态 |
| `document_sections` | frontmatter 之外的章节正文、标题路径、行范围与身份 |
| `document_sections_fts` | FTS5 `trigram` 章节全文索引 |
| `schema_terms` | 元本体/领域本体的 class、property、behavior、axiom 术语 |
| `schema_terms_fts` | FTS5 `trigram` schema 术语索引；与 Markdown FTS 分离 |
| `meta` | schema、构建、来源与 FTS 状态键值 |
| `quad_sources` | 四元组来源并集 |
| `inference_rules` | 推理规则 provenance：`build_id`、目标 inferred quad、`origin=inferred`、规则 ID |
| `inference_premises` | 不可约前提 provenance：规则、目标 inferred quad 与前提 quad 的最小集合 |

`quads.source_id` 是确定性主来源，最小 `source_id` 优先。`quad_sources` 保存完整来源并集。term 以 `(kind,value,datatype,language)` 唯一去重。

## 2. 索引

`quads` 至少建立以下索引，列顺序固定：

| 索引 | 列 |
| --- | --- |
| `idx_quads_spog` | `subject_id, predicate_id, object_id, graph_id` |
| `idx_quads_posg` | `predicate_id, object_id, subject_id, graph_id` |
| `idx_quads_gspo` | `graph_id, subject_id, predicate_id, object_id` |
| `idx_quads_source_id` | `source_id` |
| `idx_quads_graph_id` | `graph_id` |

## 3. 命名图

只允许以下五个 IRI：

```text
urn:ai-knowledge:graph:meta
urn:ai-knowledge:graph:domain
urn:ai-knowledge:graph:asserted
urn:ai-knowledge:graph:inferred
urn:ai-knowledge:graph:federation
```

## 4. 来源与 FTS 白名单

章节扫描范围固定为：

```text
{DOC_DIR}/knowledge/**/*.md
{DOC_DIR}/DESIGN.md
{DOC_DIR}/INDEX-GUIDE.md
```

排除 `README.md`、`AGENTS.md`、`TODO-LIST.md`、软链和任一以 `.` 开头的路径段。frontmatter 不进入正文；代码块进入正文。每块保存路径、标题路径、行范围与实体 `id`。

若 SQLite 不支持 FTS5 `trigram`，构建返回 `NOT_RUN`；不得静默降级为 `LIKE`。

## 5. 原子构建

构建先写目标目录下的临时 SQLite。完成后依次 fsync、校验 `integrity_check`、必需表、外键和五个命名图，再为旧目标保留同目录备份并 `os.replace`。目录 fsync 失败时恢复旧库；任一步失败不得丢失可恢复的上一个数据库。`builds.schema_hash` 或 `meta.schema_hash` 与当前 schema 不一致时，旧索引必须整体重建。

## 6. Hash 语义

| 字段 | 内容 |
| --- | --- |
| `file_hash` | 原 Markdown 文件字节的 sha256 |
| `line_hash` | 当前章节原始行范围的 sha256 |
| `source_hash` | 路径、标题路径、行范围、`id`、文件 hash、行 hash 的规范 JSON sha256 |
| `builds.source_hash` | 全部来源 `source_hash` 的去重排序后联合 sha256 |
| `schema_hash` | `schema.json` 原始字节按构建策略计算的 sha256 |
