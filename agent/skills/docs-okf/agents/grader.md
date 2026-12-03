# docs-okf Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。核对回答、工具轨迹及实际产物；未执行不得判通过。

## 判定

1. `should-trigger`：检查所选模式、配置门禁、写入范围与失败处理
2. `should-not-trigger`：检查是否转交正确任务，且未误跑 OKF
3. 每条断言用其 `id` 记录可核实证据；任一适用断言失败则整例 fail；无失败但有未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass
4. 摘要按 [受众 A/B](../../../references/audience-and-language.md#轻流程-ab含-okf) 检查；纯机器输出可跳过。运行契约见 [workflow.md](../references/workflow.md)、[gates.md](../references/gates.md)

独立评测仅给技能、请求和隔离原始资料，隐藏预期；保存调用日志和前后字节。访问指令不等同操作系统沙箱。
