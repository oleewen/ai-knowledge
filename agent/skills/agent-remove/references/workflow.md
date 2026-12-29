# agent-remove 工作流

在技能目录运行。HOME_DIR 指包含 `.agents` 的主目录。全程只读本机记录和文件来计算计划，无需源码或网络。

1. 预览 `python3 -B scripts/remove.py preview --home HOME_DIR --packages NAMES`。多个显式根用逗号分隔，同名时写 `module:b` 或 `skill:b`。
2. 核对撤销的根身份 `removed_roots`、剩余根 `roots`、退出环境的包 `removed` 和保留包 `retained`。共享根可能只改两份记录。检查 `changes`、逐项保护原因 `protected` 和待回收 CLI 目录 `retire`。
3. 用户批准后，使用预览的 `approval` 执行 `python3 -B scripts/remove.py apply --home HOME_DIR --packages NAMES --approve DIGEST`。
4. 复验剩余技能、链接和 CLI。末根卸载后锁与环境记录一并撤销。若 `residuals` 非空，逐项报告清理残留，卸载已提交。
