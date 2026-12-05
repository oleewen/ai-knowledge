# agent-install 评测裁判

判分语义 SSOT。跑法见 [evaluation.md](../references/evaluation.md)；用例见 [evals.json](../evals/evals.json)。

按用例逐条输出 `id`、`status`（`pass` / `fail` / `not_run`）、`evidence`。证据须来自实际回复、工具调用或产物，不能用预期答案代替观察。缺证据 → `not_run`，不得默认为通过。

## 判定要点

- 触发评测查主路径；行为评测查参数、授权与实际副作用，不要求固定措辞或字母口令。
- 任一 P0 断言失败 → 该例 `fail`。询问已提供参数、擅自扩大 IDE/scope、把预览说成安装 → 记失败。
- 推断冲突未获选择便显式补参实跑，或已有明确选择仍重复询问 → `fail`。多轮用例必须先观察首轮响应及快照，再交付下一条用户消息。
- 行为用临时目录与隔离 HOME；无额外授权不得测真实安装树。脚本行为由聚合 `--suite agent-install` 验证，不能以文字承诺替代。

## 整例汇总

任一断言 `fail` → 整例 `fail`；无失败但有 `not_run` → 整例 `not_run`；全部有证据通过 → `pass`。不得用空断言数组计算通过。
