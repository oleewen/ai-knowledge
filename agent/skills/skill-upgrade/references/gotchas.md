# skill-upgrade 排障

症状 → 处置。误判见 [anti-patterns.md](anti-patterns.md)；停点见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| lock 不可读或格式不兼容 | 标「检查失败」；不改 lock、不推定无源；报告原错误 |
| 远端检查 HTTP 429 / 认证失败 | 保留原来源；标检查失败，不触发换源 |
| 命令退出 0 但 lock/安装内容对不上 | 标「未核实」；对照输出与磁盘后再交付 |
| 具名范围但 CLI 只能全量 update | 停在计划；可提逐项 add 替代方案并确认覆盖差异，见 [parameters](parameters.md) |
| 软链目标指向本仓 Agent 树 | 分流 agent-install；勿当生态技能 update |
| 补源搜索无结果 | 记「未找到」；保留原技能；扩大查询须再获同意 |
| 执行中途命令失败 | 列出已成功/失败/未执行；不自动重试、换源或回滚 |
| `--suite skill-upgrade` 找不到 runner | 本技能未注册聚合套件；见 [evaluation](evaluation.md) |
