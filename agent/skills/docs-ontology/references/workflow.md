# docs-ontology 主线

轻流程：参数收口后执行 `generate` / `validate` / `build`，再按需只读查询；失败即停。无单元循环、无 grilling、无强制 `C/M/G/S/F`。严格 ontology 校验、构建与查询的新权威是本技能；docs-okf 在兼容窗口内保持 legacy/reference。

## 输入

| 项 | 来源 | 缺省 |
| --- | --- | --- |
| 机器 schema | `agent/ontology/schema.json` | 固定；自校验失败即停 |
| 派生视图 | `agent/semantics/schema/ontology/{vocabulary,shapes}.ttl`、`profile.schema.json`、`capabilities.json` | 由机器 schema 生成 |
| 视角范围 | `--perspective {business,product,application,data,technical}`（仅 `validate`） | `data`；`build` 不接受该参数，必须校验全部五个视角 |
| 实体根 | `{company,solution,system,application}/knowledge/**` | 固定 |
| 来源清单 | 各 `{DOC_DIR}/knowledge-links.yaml` | 可空；只投影已登记目标 |
| 查询索引 | `{DOC_DIR}/.knowledge-index/knowledge.sqlite3` | `build` 原子生成；查询只读 |

## 触发模型

| 场景 | 动作 |
| --- | --- |
| `docs-publish` §4 / `docs-upgrade` §6 完成 | 唤起 `generate`（warn-only） |
| `docs-build` §7 终检 | 唤起 `validate`（warn-only） |
| 兜底（提交前 / 未来 CI） | `validate-ontology.sh`（generate→逐视角 direct validate，fail-closed） |
| 日常查询 | `knowledge_ontology.py search/entity/neighbors/path/stats/sparql`；先 `build`，索引可删除重建 |

`generate` 把 `schema.json` 的字节 sha256 写入派生产物头注释与 `ak:sourceHash` 三元组。`validate` 始终从 Markdown + `schema.json` 重建图，不读取或信任 `.knowledge-index/knowledge.sqlite3`；删除 SQLite 不改变校验结论。`search/entity/neighbors/path/stats/sparql` 才读取派生 SQLite。

## 0. 安装依赖

```bash
bash agent/skills/docs-ontology/scripts/install-deps.sh
```

幂等；安装 `rdflib==7.6.0` / `pyshacl==0.40.2` / `owlrl==7.6.2` / `pyparsing==2.4.7` / `PyYAML==6.0`。任一运行依赖缺失时，统一 CLI 在导入 RDF 栈前停止并退出码 `2`；带 `--json` 时返回六键 JSON：`status=NOT_RUN`、`errors[0].code=DEPENDENCY_MISSING`，无 `--json` 时为简短文本错误；不得 traceback 或降级为 `PASS`。

## 1. generate

```bash
python3 agent/skills/docs-ontology/scripts/generate.py --perspective data
```

- 读取并校验机器 schema，再派生 vocabulary、SHACL shapes、Profile JSON Schema 与 capability 视图。
- `vocabulary.ttl`：31 类（`rdfs:Class`，含 BSD-L1/2/3 子类）、6 组动词（`rdf:Property` + `ak:reverse`）、5 视角、4 层。
- `shapes.ttl`：每个实体类一个 `sh:NodeShape`；required → `sh:minCount 1`；`→Target` → `sh:class`；forbidden → `sh:not`。
- `--perspective` 只给该视角类加 `sh:targetClass`；其余类仍可被 `sh:class` 引用但无 `targetClass`。
- 产物固定写入 `agent/semantics/schema/ontology/`（跟踪）；`generate` 不写 `{DOC_DIR}/.knowledge-index/`。
- 严格查询索引由 `build` / `build_database` 单独生成：term/quad、来源、章节、FTS 与推理 provenance 写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。Schema 与 hash 契约见 [index-schema.md](index-schema.md)。

## 2. validate

```bash
# 统一入口
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py validate [--docs-dir DIR] [--json]
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py build [--docs-dir DIR] [--json]

# 兼容旧入口
python3 agent/skills/docs-ontology/scripts/validate.py
python3 agent/skills/docs-ontology/scripts/validate.py --build-db
```

校验顺序固定为：

```text
schema 自校验
  -> Markdown 扫描与 Profile v2 解析
  -> asserted 命名图
  -> SHACL(meta + domain + asserted)
  -> OWL-RL
  -> inferred 命名图
  -> closure consistency
  -> 可选原子 SQLite 替换
```

五个命名图始终分离：

| 图 | 内容 |
| --- | --- |
| `meta` | 元本体 TBox / SHACL 定义 |
| `domain` | 领域本体 TBox / SHACL 定义 |
| `asserted` | Markdown frontmatter 与正文关系 |
| `inferred` | OWL-RL 新增三元组 |
| `federation` | `knowledge-links.yaml` 的已登记投影 |

- 每个 inferred triple 必须找到可验证的 asserted/TBox premise 集；经确定性删除后保存不可约前提、OWL 规则 ID、build ID、`origin=inferred` 和来源并集。没有来源即失败。
- SHACL 只接收 `meta + domain + asserted`；inferred 与 federation 不参与 asserted 图形状校验。
- 关系按机器 schema 的允许边判定：跨层仅由下层单侧声明；同层反向关系必须双边；`PD.uses_to SYS` 为单侧消费例外；APP/MW `uses_to` 只接受机器 schema 声明的端点；不按路径、名称相似度或目录猜测目标。
- 本地 `knowledge-links` 目标缺失为 `FAIL`；外部目标不可读为 `UNVERIFIED`；`meta` 安装源登记不作为实体联邦边。
- closure 重算缺少任一预期 inferred edge 即 `FAIL`，不得以局部 PASS 掩盖。

### 直接校验与建库

- `validate_direct(config)` 只解析 Markdown + schema，绝不读取持久化 SQLite。
- `build_database(config)` 先完成全部校验，再写同目录临时 SQLite、fsync、完整性与表/索引检查，最后 `os.replace`；任一步失败保留旧库。
- schema hash 变化不迁移旧推论；整库从 Markdown + 当前 schema 重建。
- 零实体为 `NOT_RUN`（退出码 `2`），不得作为通过证据。

### 统一查询门面

```bash
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py search "检索词" --limit 10 --json
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py entity IDENTITY --json
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py neighbors IDENTITY --depth 2 --direction both --json
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py path SOURCE TARGET --depth 3 --json
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py stats --json
python3 agent/skills/docs-ontology/scripts/knowledge_ontology.py sparql --query "SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 10" --json
```

- 默认库：`{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；`--db-path` 仅用于测试、影子对照或隔离验证。
- `search` 只检索 FTS 白名单 `knowledge/**/*.md`、`DESIGN.md`、`INDEX-GUIDE.md`，使用 FTS5 trigram 与 BM25；不得用 `LIKE` 静默回退。
- `entity` 身份顺序固定：`node_key` → `full_id` → 兼容模式 `id`。多候选 `AMBIGUOUS`，零候选 `NOT_FOUND`，只有未解析图/联邦节点时 `UNVERIFIED`；`--no-legacy-compatibility` 可关闭短 ID 查询。
- `neighbors` 深度 `1..3`、方向 `in/out/both`；`path` 仅正向显式边、最大深度 `1..3`；两者均去重并防环。
- `stats` 只查 SQLite 计数：documents、sections、entities 与按四命名图的 edges，不重建 RDF Dataset。
- `sparql` 先用 RDFLib parser/algebra 解析并白名单校验，再执行本地只读 SP2；只支持 BGP、`SELECT` / `ASK` / `CONSTRUCT`、`GRAPH`、`ORDER` / `LIMIT`。
- SP2 上限固定为 `max_rows=1000`、`max_scan=100000`、`timeout_seconds=5`；超限、`FILTER` / `OPTIONAL` / `UNION` / `MINUS` / `FROM` / `FROM NAMED` / 属性路径 / 聚合 / `SERVICE` / `UPDATE` / Graph Store Protocol / `OFFSET` / `BIND` / `DISTINCT` / `REDUCED` / `VALUES` / `ORDER EXPRESSION` / 子查询 `SUBQUERY` 均在加载数据集前返回 `UNSUPPORTED`/退出 `3`，不返回部分结果；子查询必须在解析期拒绝，不得先读库再在求值期报错，也不得把内部代数节点名暴露给用户。
- `neighbors.results[0]` 固定含 `nodes/edges/depth/direction`；`path.results[0]` 固定含 `found/path/nodes/edges/max_depth/forward/cycle_safe`。边携带方向、图、origin 与可获知 provenance。
- 非正 `limit` 是用法错误：直接查询抛 `ValueError`，CLI 返回 `UNSUPPORTED` 与退出码 `3`，并保留已解析的 query 字段。
- `--json` 顶层键固定为 `status`、`command`、`query`、`results`、`coverage`、`errors`；实体/命中项包含路径、标题路径、行范围、`full_id`、trust 与可获知 provenance。实体与命中项的 `trust` 必须携带共享 `ai-knowledge/trust-v2` 结果字段 `score`、`label`、`basis`、`formula`、`official_trust_tier`；`trust.status` 仍是查询状态与退出码的唯一判定依据，不得被分数覆盖。非 JSON 模式渲染结构化摘要，`neighbors/path` 不省略节点、边与路径约束；边 provenance 至少展开到 `path:line_start-line_end`；SPARQL 结果按类型输出 rows、boolean 或 triples。
- `docs-ontology` 不补写 `INDEX-GUIDE.md` 或根 `AGENTS.md`；索引仅作派生定位，事实必须回读 Markdown。

## 兼容窗口：隔离影子对照

`scripts/ontology/shadow.py` 接收 `old_repo`、`new_repo` 与 fixture 列表，将每个 fixture 复制到独立 old/new 临时仓库后分别运行 legacy docs-okf 与 docs-ontology。清理与结果口径：

- legacy docs-okf 使用临时仓库内固定 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；docs-ontology 使用临时仓库内 `--db-path`。
- FTS 必须调用两引擎实际 `search` 面；不得自写 phrase-only oracle。查询前固定加 `--`，避免 `-` 开头查询被当作 CLI 选项。比较实际路径命中，保留 docs-okf 的“短语 OR 单词”语义和 docs-ontology 的 `knowledge/**` + `DESIGN.md` + `INDEX-GUIDE.md` 白名单差异。
- 任一 search 子进程失败都必须 fail closed：写入 blocking `fts` 差异与 `search_errors`，并令 `retirement_ready=false` / `ok=false`；两侧同为空集不得视为匹配。
- sections 比较实际 `(path, title_path, line_start, line_end, source_hash)`；coverage 比较状态对象（build/database/entities/relations/sections/fts/errors），不比较计数替代物。
- trust-v2 先比较两引擎原始 status/结果。默认 raw trust 差异为 blocking；若冻结 fixture 需兼容 waiver，必须在 `shadow.json` 声明 `trust_identity_waivers`，并在报告 `waivers` 与 raw/unwaived 计数中显式呈现。禁止隐式改写 legacy identity。
- fixture 必须提供固定 `now`。缺失时报告 `deterministic=false`、`retirement_ready=false`、`ok=false`；不得用运行时钟生成 retirement 证据。
- `identity`、`relations`、`fts`、未 waiver 的 `trust` 差异为 blocking；sections、errors、coverage 与已声明 waiver 保留审计。raw blocking 与 unwaived blocking 均须输出。
- 原 fixture 与临时副本的 `INDEX-GUIDE.md` / `AGENTS.md` 均须保持哈希不变；任何 navigation/source write 使 `ShadowReport.isolated=False`。
- `retirement_ready` 只在 `deterministic`、`isolated`、无 search 失败且未 waiver 的 `blocking_count=0` 同时成立时为 true；冻结 fixture 的 unwaived `blocking_count` 必须为 `0`，才能进入下一阶段；cutover 仍需独立计划与 consumer closure 证据。

```python
from ontology.shadow import ShadowFixture, compare_engines
report = compare_engines(
    old_repo=".",
    new_repo=".",
    fixtures=[ShadowFixture("frozen", fixture_repo, fixture_repo)],
)
assert report.ok and report.blocking_count == 0
```

## 3. 状态与退出码

| 状态 | 退出码 |
| --- | --- |
| `PASS` / `NOT_APPLICABLE` / `LAYER_CROSS` | `0`（聚合规则见 `ontology.status`） |
| `FAIL` / `NOT_FOUND` | `1` |
| `UNVERIFIED` / `NOT_RUN` | `2` |
| `AMBIGUOUS` / `UNSUPPORTED` / 用法、配置或环境错误 | `3` |

同一批次先输出确定性排序的报告项，再按六态聚合；`FAIL` 优先于 `UNVERIFIED` / `NOT_RUN`，无实体绝不落 `PASS`。查询状态独立于校验状态；`NOT_FOUND` 退出 `1`，`UNVERIFIED` 退出 `2`，`AMBIGUOUS` / `UNSUPPORTED` 退出 `3`。

## 4. 分阶段扩展

| 阶段 | 范围 |
| --- | --- |
| 已完成 | 全五视角（business/product/application/technical/data） |
| 已完成 | cardinality → `sh:maxCount`；`no_cross_layer_writeback` → SHACL SPARQL；`upper_no_lower_entity` 留文本层 |
| 已完成 | OWL-RL inferred graph、不可约 provenance、closure recheck、直接校验与原子建库 |
| 已完成 | SPARQL SP2 本地只读子集、预执行拒绝与资源上限 |
