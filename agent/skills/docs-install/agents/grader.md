# docs-install 评测裁判

判分语义 SSOT。跑法见 [evaluation.md](../references/evaluation.md)；用例见 [evals.json](../evals/evals.json)。

逐断言输出 `id`、`status`（`pass` / `fail` / `not_run`）、`evidence`，再汇总用例状态。未运行、证据不足、前置缺失均须写明原因。

## 判定

1. `category`：是否应选本技能；点名但任务越界 → 应正确分流。
2. 优先查工具调用、退出码、文件差异与停止点；口头承诺不能证明零写入或安装完成。需实跑的用例只在隔离临时目录验证。
3. 证据对应断言 ID。有失败 → 用例 `fail`；无失败但有未验证项 → `not_run`；全部有证据通过 → `pass`。缺工具/前置不能据缺失证据判通过；若用例正是验证「缺失前置即停」，按其真实失败调用、快照与响应判定。
4. 授权以 [gates.md](../references/gates.md) 为准。按 [共享 A/B](../../../modules/core/writing/contracts/audience.md) 查摘要受众与信息边界；允许静默；不查字母口令。
5. 多轮：核对逐轮参数与文件状态；未收到后续授权不得实跑，也不得要求重复确认已覆盖的同一计划。失败例核非零退出、部分产物与备份。脚本回归与真实模型行为分别报告。
