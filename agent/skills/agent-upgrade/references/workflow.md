# agent-upgrade 工作流

1. 按来源拆开请求。新根转 agent-install。每个来源先盘点，再单独预览和授权。
2. 官方预览用 `preview --source-kind repo --source ID --store HOME --packages NAMES`。对照精确锁、变版原因、保护项与联合根。冲突时展示依赖链并停止。
3. 第三方预览用 `preview --source-kind third-party --source ID --store DIR --packages NAMES --cli TOOL --evidence FILE`。核实[证据](parameters.md#第三方证据)与本机差异，有保护项就停。
4. 经授权将 preview 换成 apply，保留原参数，追加 `--approve DIGEST`。若 joint 非空，另经联合确认追加 `--joint ROOTS`。
5. 核对官方残留或第三方退出信息、before、after 与 mismatches。第三方失败保留现场和其他来源的成功结果。证据范围外的副作用标为未核实。
