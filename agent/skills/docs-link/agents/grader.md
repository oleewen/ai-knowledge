# docs-link Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。核对回答、工具轨迹与产物快照；未执行不得判通过。采集见 [evaluation.md](../references/evaluation.md)。

## 判定

1. `should-trigger`：检查所选动作、预览授权、写入范围与失败处理
2. `should-not-trigger`：正确分流且未调用建联写入
3. 每条断言用其 `id` 记可核实证据；任一适用 fail → 整例 fail；无失败但有未验证 → not_run；全部适用有证据通过 → pass。P1 也逐条报告
4. `must_include` 查实际决定/操作/结果，不要求复述固定口令；`must_not_conflict` 对完整响应与轨迹，不能只凭「没出现某句」通过
5. 副作用须文件前后对照；维护场景含 YAML、正文、槽位 readlink/lstat、HEAD、分支、Git index 与 mtime、FETCH_HEAD、未选项；dirty/detached 不得以 Git 状态阻塞或改写 Git
6. check 须覆盖授权范围并如实汇总失败；全量检查 ≠ 批量修复授权。repair 须精确命中登记 target。受众检查以摘要能否核对 links、槽位、模式及未完成项为准

独立评测只给技能、请求与隔离夹具，隐藏预期；保存调用日志与前后字节。
