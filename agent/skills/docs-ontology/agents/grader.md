# docs-ontology Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。核对回答、工具轨迹及实际产物；未执行不得判通过。

## 判定

1. `should-trigger`：只读 `agent/semantics/ontology/schema.json`、通过 schema 自校验、把 TBox 写到 `agent/semantics/schema/ontology/`；graph/query/trust/schema 请求必须进入统一 8 命令门面。
2. 生成：产物必须由 schema 派生且可重建；不得手改 `vocabulary.ttl` / `shapes.ttl` 当作事实源。
3. 校验：pyshacl 结果如实报告 `conforms`；违例须给 Focus Node / Source Shape / Message；未覆盖视角记 `NOT_RUN`，不得宣称全量通过；空实体集不得 PASS。
4. 查询：`search/entity/neighbors/path/stats/sparql` 只读 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3` 或其隔离 `--db-path`；状态与退出码必须符合 [acceptance.md](../references/acceptance.md)。
5. SPARQL：只允许 BGP、`SELECT`/`ASK`/`CONSTRUCT`、`GRAPH`、`ORDER`/`LIMIT`；不支持能力在执行前返回 `UNSUPPORTED`/`3`，不得部分求值或引入端点。
6. 兼容：`docs-okf` 只作 legacy/reference；identity / relation / FTS / 未 waiver trust 差异阻断 retirement，固定 now 与隔离影子报告缺一不可。
7. 退役：检查 `blocked_by_consumer_todos` 与 `shadow_blocking_differences` 均未闭环时不得删除 `docs-okf`、旧表、旧导航块或已安装 Skill；fixture 零阻断不等于全仓退役获批。
8. `should-not-trigger`：实体正文提取与五视角构建转交 docs-build；导航写入转交 docs-indexing/docs-build。OWL-RL 只能在 SHACL 通过后运行。
9. 每条断言用其 `id` 记录可核实证据；任一适用断言失败则整例 fail；无失败但有未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass。

运行契约见 [acceptance.md](../references/acceptance.md)、[workflow.md](../references/workflow.md)、[gates.md](../references/gates.md)。独立评测仅给技能、请求和隔离原始资料，隐藏预期。
