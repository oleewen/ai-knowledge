# 执行步骤

1. 只读核对：`python3 scripts/link.py view --doc /path/to/docs`，报告 `parent_status`、`children_status`、`references_status` 与 `problems`。也可省略 `--doc`，按当前位置选择唯一库。
2. 预览关系动作：
   - 归属：`python3 scripts/link.py preview --action link --child /path/child --parent /path/parent`；变更或解除分别改用 `reparent`、`unlink`。
   - 引用：`python3 scripts/link.py reference-preview --action add --consumer /path/consumer --target /path/target`（解除用 `remove`）。
   - 展示 `writes`、各侧 `before`/`after` 和 `approval`，不公开凭据。
3. 按[门禁](gates.md)确认后执行同名命令改为 `apply` 或 `reference-apply`，追加 `--approve` 与原 approval，其他参数保持不变。
4. 复跑 `view` 或预览确认无剩余差异；部分失败时只重试未写一侧。

关系仅保存每项的 `id`、`repository`、`directory`。parent 最多一个且须为相邻上层；双方声明匹配才生效。`children` 可多项，`references` 只写消费库。不自动克隆、Commit 或 Push。
