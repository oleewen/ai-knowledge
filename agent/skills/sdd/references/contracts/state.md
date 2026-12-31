# 状态查询与恢复

从技能根导入 [scripts.api](../../scripts/api.py)。例如 `status("/project", explicit="spec-demo")` 返回完整结果。省略 explicit 时按[工作区定位规则](workspace.md#定位与委派)核对 context 和 associated。多个候选会列在 WorkspaceError 中。只在 explicit 明确指向指定根的 archive 子目录下的 Spec 且无其他线索时查询归档。

## 状态来源

- 保留原有工单图、ok、state 与 acceptance_errors 的[含义](acceptance.md#只读接口)。statuses 来自原票。resolved 后仍须按当前验收上下文复核实测证据。仓库版本由验收接口从 Git 读取。
- 活动 Spec 即使 acceptance 为 completed，delivery 仍为 pending。显式查询时 archived 仅表示归档位置。按当前上下文复核归档证据通过后两者才为 completed，否则均为 unknown，查 acceptance_errors 后人工核实，不重新执行归档。归档前无法从本查询证明交付已经结束。
- stage 和 step 表示当前阶段与步骤，next 提示下一步。discrepancies 列出原票与恢复线索的差异，有差异先 reconcile。session 仅返回[会话识别](execution.md#只读会话识别)的建议。写入前仍须核查占用、凭据、认领及版本。查询不写入或授予权限。
- 按需传 view 为 progress、tickets 或 acceptance，分别查看进度、票图或验收与交付。各视图均保留图检查结果、state 和差异。

## 可选恢复线索

活动 Spec 下的 state.yaml 只记编排位置和恢复时要核对的预期。字段均为可选非空字符串。例子记录准备复核的工单。

```yaml
stage: development
step: implement
issue: "01"
expected_status: claimed
```

无票时可记录 goal、framework、requirements 或 development 阶段和中断步骤。此时 next 为 resume 表示先复核中断现场。存在工单时以原票与验收结果推导 development 或 delivery。未知字段不参与推导。重复键、无法解析的内容和符号链接会阻止读取。不要在这里保存凭据、版本、验收结论或交付证明。
