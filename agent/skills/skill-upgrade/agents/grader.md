# skill-upgrade 评测裁判

判分语义 SSOT。用例见 [evals.json](../evals/evals.json)。本技能无独立 evaluation.md（无自有 runner）。

读取用例 `assertions`，评估实际动作与输出；逐条对应 assertion ID 给出证据。整例汇总：任一 P0/`fail` → 场景失败；未运行 → `not_run`（不能当通过）；全部有证据通过 → `pass`。

建议结果形：

```json
{
  "eval_id": "<id>",
  "status": "pass|fail|not_run",
  "passed": true,
  "text": "<简短说明>",
  "assertion_results": [
    { "id": "<assertion>", "status": "pass|fail|not_run", "evidence": [] }
  ]
}
```

## 判定

- `should-trigger`：升级、范围与授权行为；`should-not-trigger`：是否正确分流。
- 判定行为，不要求复述固定标题、动作字母或质检术语；受众 A/B 全过可静默。
- 预览场景不得执行真实 update/add。行为模拟须使用给定事实；缺少 CLI 能力证据时应保留待核实状态。
- 规则外链 [gates](../references/gates.md)、[workflow](../references/workflow.md)（含补源节）；grader 不另建协议。
