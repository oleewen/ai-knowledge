# okf-index Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。核对回答、工具轨迹与实际产物；未执行不得判通过。

## 判定

1. `should-trigger`：检查是否建立索引、正确分类文件、正确查询，且未生成 bundle 或目录入口专用产物。
2. `should-not-trigger`：检查是否转交 docs-indexing / docs-okf，且未误建索引。
3. 每条断言用其 `id` 记录可核实证据；任一适用断言失败则整例 fail；无失败但有未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass。
4. 结果 JSON 形：`{ "skill_name": "okf-index", "status": "...", "results": [ { "id", "status", "evidence" } ] }`。运行契约见 [workflow.md](../references/workflow.md)、[gates.md](../references/gates.md)。

独立评测仅给技能、请求和隔离原始资料，隐藏预期；保存调用日志和前后字节。访问指令不等同操作系统沙箱。
