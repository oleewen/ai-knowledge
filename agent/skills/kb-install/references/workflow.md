# kb-install 工作流

1. `python3 -B scripts/install.py preview --target T --identity ID --layer LAYER --source SRC --repo-dir REPO --agent-root AGENT`
2. 核对目标为空，以及身份、层级、路径和来源。
3. 授权后 `apply --approve DIGEST`。
4. 复验 `.docsconfig`、来源层级模板和文档根身份文件。
