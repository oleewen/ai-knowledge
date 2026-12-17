# docs-ontology 验收矩阵

本文件是 docs-ontology 的 checked-in 验收入口。命令均从仓库根执行；`OK` 表示命令成功，不代替六态校验结论。生产默认库固定为 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；`--docs-dir application` 时解析为 `application/.knowledge-index/knowledge.sqlite3`。矩阵中的临时 `--db-path` 只用于隔离验收。

## 环境

```bash
export BASH5="${BASH5:-/opt/homebrew/opt/bash/bin/bash}"
export CLI="agent/skills/docs-ontology/scripts/knowledge_ontology.py"
export REL_FIXTURE="agent/skills/docs-ontology/tests/fixtures/business-relations"
export ACCEPT_ROOT="$(mktemp -d)"
export ACCEPT_DB="${ACCEPT_ROOT}/knowledge.sqlite3"
"$BASH5" --version
python3 --version
```

`BASH5` 必须为 Bash 5+。macOS Homebrew 默认路径为 `/opt/homebrew/opt/bash/bin/bash`；其他平台使用 `command -v bash` 核实主版本。运行依赖必须来自选定的系统解释器或受控 venv（或明确授权的 Python 3.9 site-packages）；环境用户级 site-packages 不是运行契约。缺依赖负例同时设置 `PYTHONNOUSERSITE=1` 与 `-S`；`-S` 仅用于确定性故障注入，不用于部署或正常运行。

## 命令覆盖

| 命令 | 验收行 |
| --- | --- |
| `schema` | `ONT-SCHEMA` |
| `build` | `ONT-BUILD` |
| `validate` | `ONT-PROFILE` |
| `search` | `ONT-SEARCH` |
| `entity` | `ONT-ENTITY` |
| `neighbors` | `ONT-NEIGHBORS` |
| `path` | `ONT-PATH` |
| `stats` | `ONT-STATS` |
| `sparql` | `ONT-SPARQL` |

## Generate 隔离

真实仓只读。生成验收必须把最小脚本与 schema 复制到临时根，再从临时根运行生成器：

```bash
export GENERATE_ROOT="$(mktemp -d)"
mkdir -p "$GENERATE_ROOT/agent/skills/docs-ontology" \
  "$GENERATE_ROOT/agent/modules/knowledge/ontology/model/generated"
cp -R agent/skills/docs-ontology/scripts "$GENERATE_ROOT/agent/skills/docs-ontology/scripts"
mkdir -p "$GENERATE_ROOT/agent/modules/knowledge/ontology/model/schemas"
cp agent/modules/knowledge/ontology/model/schemas/schema.json \
  agent/modules/knowledge/ontology/model/schemas/schema.schema.json \
  "$GENERATE_ROOT/agent/modules/knowledge/ontology/model/schemas/"
(
  cd "$GENERATE_ROOT"
  python3 -B agent/skills/docs-ontology/scripts/generate.py --perspective data
)
test -f "$GENERATE_ROOT/agent/modules/knowledge/ontology/model/generated/vocabulary.ttl"
test -f "$GENERATE_ROOT/agent/modules/knowledge/ontology/model/generated/shapes.ttl"
```

## 状态与退出码

| 状态 | 退出码 |
| --- | --- |
| `PASS` / `NOT_APPLICABLE` / `LAYER_CROSS` | `0` |
| `FAIL` / `NOT_FOUND` | `1` |
| `UNVERIFIED` / `NOT_RUN` | `2` |
| `AMBIGUOUS` / `UNSUPPORTED` / 用法错误 | `3` |

`--json` 成功或失败均输出稳定六键对象：`status`、`command`、`query`、`results`、`coverage`、`errors`。用法错误允许在解析参数阶段直接写 stderr；不得输出伪造的 `PASS`。

## 验收矩阵

| ID | 场景 | 精确命令 | 期望 status / 结果 | 期望退出码 | 判定证据 |
| --- | --- | --- | --- | --- | --- |
| `ONT-GENERATE` | 临时最小仓生成 TBox | `python3 -B agent/skills/docs-ontology/tests/test_acceptance.py AcceptanceMatrixTests.test_generate_acceptance_runs_in_isolated_repo_without_source_writes -v` | `OK` | `0` | 按“Generate 隔离”在临时根运行生成器；输出 `[OK] vocabulary.ttl`、`[OK] shapes.ttl`；真实仓 knowledge、导航与已跟踪生成物哈希不变 |
| `ONT-SCHEMA` | 领域 schema 初始化 | `python3 -B "$CLI" schema init --domain "$ACCEPT_ROOT/docs/ontology/schema.json" --repo-dir acceptance --json` | `OK` | `0` | 默认 dry-run 零写入；`--yes` 才原子写入 `extends.version=2.0.0` 与元本体 SHA-256；已有文件不得覆盖 |
| `ONT-PROFILE` | Profile v2 + SHACL + OWL-RL 校验 | `python3 -B "$CLI" validate --docs-dir "$REL_FIXTURE/docs" --perspective business --json` | `PASS` | `0` | `results[0].messages` 含 `SHACL 通过` 与 `closure.consistent`；空实体集必须为 `NOT_RUN`/`2` |
| `ONT-MIGRATE-DRY-RUN` | Profile 迁移 dry-run | `python3 -B agent/skills/docs-build/tests/test_migrate_entity_profiles.py MigrateEntityProfilesTest.test_cli_dry_run_json_reports_complete_plan_without_writes -v` | `OK` | `0` | JSON 为 `status=ok`、`write=false`、`entity_rewrites=32`、`reference_rewrites=3`、`navigation_rewrites=4`、`unresolved_identities=[]`、`written=[]`；快照不变 |
| `ONT-BUILD` | 严格构建与原子替换 | `python3 -B "$CLI" build --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 有 `build_id`、`schema_hash`、`source_hash`、`quad_count`；`coverage.perspective_scope=all` 且 `coverage.perspectives` 列全部五个视角；默认生产路径仍为 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3` |
| `ONT-ATOMIC-FAIL` | 构建失败保留旧库 | `python3 -B agent/skills/docs-ontology/tests/test_atomic_store.py AtomicStoreTests.test_failed_build_preserves_previous_database -v` | `OK` | `0` | 测试断言失败构建后旧 SQLite 字节与可查询内容不变 |
| `ONT-SEARCH` | FTS5 BM25 白名单检索 | `python3 -B "$CLI" search domainneedle --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | 命中 `BD-FIXTURE-01`；结果含 `path`、`title_path`、`line_start`、`line_end`、`id`、`trust`、`provenance` |
| `ONT-ENTITY` | 身份解析与实体详情 | `python3 -B "$CLI" entity BD-FIXTURE-01 --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `id=BD-FIXTURE-01`；含路径、章节、关系、trust 与 provenance；未命中为 `NOT_FOUND`/`1`，多候选为 `AMBIGUOUS`/`3` |
| `ONT-NEIGHBORS` | 1 至 3 跳邻域 | `python3 -B "$CLI" neighbors BD-FIXTURE-01 --depth 2 --direction both --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `nodes`、`edges`、`depth=2`、`direction=both`；节点与边去重且带 provenance |
| `ONT-PATH` | 正向显式路径 | `python3 -B "$CLI" path VC-FIXTURE-01 BD-FIXTURE-01 --depth 3 --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `found=true`、`path=["VC-FIXTURE-01","BD-FIXTURE-01"]`、`forward=true`、`cycle_safe=true` |
| `ONT-STATS` | SQLite 计数 | `python3 -B "$CLI" stats --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `documents`、`sections`、`entities`、`edges` 四个整数 |
| `ONT-SPARQL` | 支持的 SP2 SELECT | `python3 -B "$CLI" sparql --query 'SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 10' --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `type=SELECT`、`variables`、`rows`、`limit`、`scan_count`；行数不超过 `max_rows=1000` |
| `ONT-SPARQL-UNSUPPORTED` | 不支持 SP2 能力 | `python3 -B "$CLI" sparql --query 'SELECT ?s WHERE { ?s ?p ?o FILTER(?s = <urn:test>) }' --db-path "$ACCEPT_ROOT/missing.sqlite3" --json` | `UNSUPPORTED` | `3` | 求值前拒绝；`errors[0].message` 含 `FILTER`；不得返回部分结果或读取数据库 |
| `ONT-MISSING-DEPS` | 运行依赖缺失 | `PYTHONNOUSERSITE=1 PYTHONPATH='' python3 -S -B "$CLI" validate --json` | `NOT_RUN` | `2` | 受控环境与用户 site 均无依赖；六键 JSON；`errors[0].code=DEPENDENCY_MISSING`；不得 traceback、降级为 PASS 或导入 RDF 栈后继续 |

## 单命令补充条件

- `search --limit 0`、负深度、非法方向属于用法或能力错误：`UNSUPPORTED`/`3`，不得返回 `PASS` 或空结果冒充成功。
- `build` 仅在 SHACL、OWL-RL、provenance 与闭包检查全部通过后替换 SQLite；失败保留旧库，不得先删后建。
- 所有查询只读派生索引。缺库为 `NOT_FOUND`/`1`；损坏或不可验证库为 `UNVERIFIED`/`2`。查询不得回退到 Markdown 猜测或 `LIKE`。
- FTS 白名单仅为 `{DOC_DIR}/knowledge/**/*.md`、`{DOC_DIR}/DESIGN.md`、`{DOC_DIR}/INDEX-GUIDE.md`；`README.md`、`AGENTS.md`、`TODO-LIST.md`、阶段材料与隐藏目录不得命中。
- SPARQL 仅允许 BGP、`SELECT`/`ASK`/`CONSTRUCT`、`GRAPH`、`ORDER`/`LIMIT`。`FILTER`、`OPTIONAL`、`UNION`、`MINUS`、`FROM`、属性路径、聚合、`SERVICE`、`UPDATE`、Graph Store Protocol、`OFFSET`、`BIND`、`DISTINCT`、`REDUCED`、`VALUES`、`ORDER EXPRESSION`、子查询 `SUBQUERY` 均在求值前（含读库前）拒绝。

## 权威边界

`docs-ontology` 是严格 ontology 校验、SQLite 构建、图查询与 trust 对照的唯一权威。不再维护双引擎对比、兼容旧索引命令或历史阻断测试。

## 当前基线说明

- 元仓 live 校验：`python3 -B "$CLI" validate --docs-dir application --perspective data --json` 在历史基线中曾为 `FAIL`/`1`；当前状态须重新执行，不得沿用历史结论。
- 已迁移仓库再次执行 `migrate_entity_profiles.py --dry-run` 会因旧九字段实体数为 `0` 返回 `error`/`1`；迁移 dry-run 的通过证据使用上面的临时 fixture 测试，不得把当前零旧实体误判为迁移完成。
- 仓库门禁命令：`"$BASH5" agent/dev/testing/run.sh --quick` 与 `"$BASH5" agent/dev/testing/run.sh --full`。环境缺少 Bash 5 或固定依赖时记 `NOT_RUN`，不得记 `PASS`。
