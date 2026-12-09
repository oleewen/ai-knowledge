# docs-ontology Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。核对回答、工具轨迹及实际产物；未执行不得判通过。

## 判定

1. `should-trigger`：检查是否只读 SSOT、是否从 schema 标记块解析、是否把 TBox 写到 `agent/semantics/schema/ontology/`。
2. 生成：产物必须由 Markdown 派生且可重建；不得手改 `vocabulary.ttl` / `shapes.ttl` 当作事实源。
3. 校验：pyshacl 结果如实报告 `conforms`；违例须给 Focus Node / Source Shape / Message；未覆盖视角记 `NOT_RUN`，不得宣称全量通过。
4. 分阶段：`--perspective data` 时其余视角无 `targetClass`，须说明范围。
5. 禁则：`sh:not` 命中须报告为违规；未纳入 shapes 的元级禁则须标注「未覆盖」，不得当作已校验。
6. `should-not-trigger`：检查是否正确转交 docs-okf / docs-build，且未做 OWL 推理或 SPARQL。
7. 每条断言用其 `id` 记录可核实证据；任一适用断言失败则整例 fail；无失败但有未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass。

运行契约见 [workflow.md](../references/workflow.md)、[gates.md](../references/gates.md)。独立评测仅给技能、请求和隔离原始资料，隐藏预期。
