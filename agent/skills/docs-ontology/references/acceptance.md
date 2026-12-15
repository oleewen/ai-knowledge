# docs-ontology 验收矩阵

本文件是 docs-ontology 的 checked-in 验收入口。命令均从仓库根执行；`OK` 表示命令成功，不代替六态校验结论。生产默认库固定为 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；`--docs-dir application` 时解析为 `application/.knowledge-index/knowledge.sqlite3`。矩阵中的临时 `--db-path` 只用于隔离验收。

## 环境

```bash
export BASH5="${BASH5:-/opt/homebrew/opt/bash/bin/bash}"
export CLI="agent/skills/docs-ontology/scripts/knowledge_ontology.py"
export REL_FIXTURE="agent/skills/docs-ontology/tests/fixtures/shadow/business-relations"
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
  "$GENERATE_ROOT/agent/semantics/ontology" \
  "$GENERATE_ROOT/agent/semantics/schema/ontology"
cp -R agent/skills/docs-ontology/scripts "$GENERATE_ROOT/agent/skills/docs-ontology/scripts"
cp agent/ontology/schema.json agent/ontology/schema.schema.json \
  "$GENERATE_ROOT/agent/semantics/ontology/"
(
  cd "$GENERATE_ROOT"
  python3 -B agent/skills/docs-ontology/scripts/generate.py --perspective data
)
test -f "$GENERATE_ROOT/agent/semantics/schema/ontology/vocabulary.ttl"
test -f "$GENERATE_ROOT/agent/semantics/schema/ontology/shapes.ttl"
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
| `ONT-SEARCH` | FTS5 BM25 白名单检索 | `python3 -B "$CLI" search domainneedle --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | 命中 `BD-SHADOW-01`；结果含 `path`、`title_path`、`line_start`、`line_end`、`id`、`trust`、`provenance` |
| `ONT-ENTITY` | 身份解析与实体详情 | `python3 -B "$CLI" entity BD-SHADOW-01 --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `id=BD-SHADOW-01`；含路径、章节、关系、trust 与 provenance；未命中为 `NOT_FOUND`/`1`，多候选为 `AMBIGUOUS`/`3` |
| `ONT-NEIGHBORS` | 1 至 3 跳邻域 | `python3 -B "$CLI" neighbors BD-SHADOW-01 --depth 2 --direction both --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `nodes`、`edges`、`depth=2`、`direction=both`；节点与边去重且带 provenance |
| `ONT-PATH` | 正向显式路径 | `python3 -B "$CLI" path VC-SHADOW-01 BD-SHADOW-01 --depth 3 --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `found=true`、`path=["VC-SHADOW-01","BD-SHADOW-01"]`、`forward=true`、`cycle_safe=true` |
| `ONT-STATS` | SQLite 计数 | `python3 -B "$CLI" stats --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `documents`、`sections`、`entities`、`edges` 四个整数 |
| `ONT-SPARQL` | 支持的 SP2 SELECT | `python3 -B "$CLI" sparql --query 'SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 10' --docs-dir "$REL_FIXTURE/docs" --db-path "$ACCEPT_DB" --json` | `PASS` | `0` | `results[0]` 含 `type=SELECT`、`variables`、`rows`、`limit`、`scan_count`；行数不超过 `max_rows=1000` |
| `ONT-SPARQL-UNSUPPORTED` | 不支持 SP2 能力 | `python3 -B "$CLI" sparql --query 'SELECT ?s WHERE { ?s ?p ?o FILTER(?s = <urn:test>) }' --db-path "$ACCEPT_ROOT/missing.sqlite3" --json` | `UNSUPPORTED` | `3` | 求值前拒绝；`errors[0].message` 含 `FILTER`；不得返回部分结果或读取数据库 |
| `ONT-MISSING-DEPS` | 运行依赖缺失 | `PYTHONNOUSERSITE=1 PYTHONPATH='' python3 -S -B "$CLI" validate --json` | `NOT_RUN` | `2` | 受控环境与用户 site 均无依赖；六键 JSON；`errors[0].code=DEPENDENCY_MISSING`；不得 traceback、降级为 PASS 或导入 RDF 栈后继续 |
| `ONT-SHADOW` | 隔离双引擎影子对照 | `python3 -B agent/skills/docs-ontology/tests/test_acceptance.py AcceptanceMatrixTests.test_shadow_zero_blocking_differences_is_required -v` | `OK` | `0` | 报告必须满足 `isolated=true`、`deterministic=true`、`retirement_ready=true`；固定 fixture 的未 waiver `blocking_count=0` 时 `ok=true` |
| `ONT-RETIREMENT` | Phase 5 停点 | `python3 -B agent/skills/docs-ontology/tests/test_acceptance.py AcceptanceMatrixTests.test_retirement_stays_blocked_without_consumer_closure -v` | `BLOCKED` | `0` | 测试通过表示两个退役门禁仍被记录为阻断；不等于允许删除 `docs-okf`、旧块、旧表或已安装 Skill |

## 单命令补充条件

- `search --limit 0`、负深度、非法方向属于用法或能力错误：`UNSUPPORTED`/`3`，不得返回 `PASS` 或空结果冒充成功。
- `build` 仅在 SHACL、OWL-RL、provenance 与闭包检查全部通过后替换 SQLite；失败保留旧库，不得先删后建。
- 所有查询只读派生索引。缺库为 `NOT_FOUND`/`1`；损坏或不可验证库为 `UNVERIFIED`/`2`。查询不得回退到 Markdown 猜测或 `LIKE`。
- FTS 白名单仅为 `{DOC_DIR}/knowledge/**/*.md`、`{DOC_DIR}/DESIGN.md`、`{DOC_DIR}/INDEX-GUIDE.md`；`README.md`、`AGENTS.md`、`TODO-LIST.md`、阶段材料与隐藏目录不得命中。
- SPARQL 仅允许 BGP、`SELECT`/`ASK`/`CONSTRUCT`、`GRAPH`、`ORDER`/`LIMIT`。`FILTER`、`OPTIONAL`、`UNION`、`MINUS`、`FROM`、属性路径、聚合、`SERVICE`、`UPDATE`、Graph Store Protocol、`OFFSET`、`BIND`、`DISTINCT`、`REDUCED`、`VALUES`、`ORDER EXPRESSION`、子查询 `SUBQUERY` 均在求值前（含读库前）拒绝。

## 影子对照直跑

以下命令输出完整 `ShadowReport`；退出码 `0` 只表示报告达到未 waiver 零阻断，不表示 Phase 5 可退役。

```bash
python3 -B - <<'PY'
import json
import sys
from pathlib import Path

root = Path.cwd()
sys.path[:0] = [
    str(root / "agent/skills/docs-ontology/scripts"),
    str(root / "agent/scripts/tools"),
]
from ontology.shadow import ShadowFixture, compare_engines

fixture = root / "agent/skills/docs-ontology/tests/fixtures/shadow/base"
report = compare_engines(root, root, [ShadowFixture("acceptance", fixture, fixture)])
print(json.dumps(report.to_dict(), ensure_ascii=False, sort_keys=True))
raise SystemExit(0 if report.ok and report.blocking_count == 0 else 1)
PY
```

固定 fixture 期望：`ok=true`、`isolated=true`、`deterministic=true`、`retirement_ready=true`、`blocking_count=0`。`retirement_ready` 自身要求未 waiver `blocking_count=0`；存在阻断差异时必须为 false。允许冻结 waiver 出现在 `raw_blocking_categories` 与 `waivers`，但未 waiver 的 `blocking_categories` 必须为空。任一次 search 子进程失败必须写入 blocking `fts`、`search_errors`，并使 `retirement_ready=false`、`ok=false`。

## Phase 5 退役门禁

| 门禁 | 当前决定 | 证据要求 |
| --- | --- | --- |
| `blocked_by_consumer_todos` | `BLOCKED` | 八个外部消费库仍记录 `docs-ontology v2 迁移契约（2026-12-10）`，状态为 `未授权执行`；未提供消费库实现、迁移或闭环证据 |
| `shadow_blocking_differences` | `BLOCKED` | 当前 fixture 只证明固定样本未 waiver 零阻断，不证明全仓冻结报告已批准；必须另行保存全仓 `ShadowReport`，且 `blocking_count=0`、`deterministic=true`、`retirement_ready=true` |

结构化证据：[evidence.json](../tests/fixtures/retirement/evidence.json) 与 [evidence.schema.json](../tests/fixtures/retirement/evidence.schema.json)。验收测试必须按 schema 读取八个消费根、逐项 `BLOCKED` 与 `未授权执行`、空 closure evidence，并确认 shadow gate 仍阻断。

phase-5-deletion: NOT_AUTHORIZED

阶段 6 readiness 只追加证据，不改变退役决定：结构化快照见 [phase6-readiness.json](../tests/fixtures/retirement/phase6-readiness.json)。快照冻结 `docs-okf` tracked tree 与固定 fixture `ShadowReport` 的 SHA-256，并列出八个消费库的 TODO-only 迁移步骤；`deletion_authorized=false`，`consumer_repositories_modified=false`。

消费库 TODO 未闭环时，不得完成退役。`docs-okf`、兼容旧命令、旧 SQLite 语义、旧索引/生成块、`INDEX-GUIDE` 的 okf 佐证块、`AGENTS.md` 的 docs-okf 契约块和已安装 Skill 均保留，待独立退役计划审批后处理。`docs-ontology` 不修改根 `INDEX-GUIDE.md` 或 `AGENTS.md`。

## 当前基线说明

- 元仓 live 校验：`python3 -B "$CLI" validate --docs-dir application --perspective data --json` 在 2026-12-11 为 `FAIL`/`1`，不得记作 PASS；修复与消费库闭环属于后续工作。
- 已迁移仓库再次执行 `migrate_entity_profiles.py --dry-run` 会因旧九字段实体数为 `0` 返回 `error`/`1`；迁移 dry-run 的通过证据使用上面的临时 fixture 测试，不得把当前零旧实体误判为迁移完成。
- 仓库门禁命令：`"$BASH5" agent/scripts/tests/run.sh --quick` 与 `"$BASH5" agent/scripts/tests/run.sh --full`。环境缺少 Bash 5 或固定依赖时记 `NOT_RUN`，不得记 `PASS`。
