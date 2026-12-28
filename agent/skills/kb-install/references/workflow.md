# kb-install 工作流

1. `python3 -B scripts/install.py preview --target T --identity ID --layer LAYER --source SRC --repo-dir REPO --agent-root AGENT`
2. 核对身份、层级、路径及 Git 来源最新四层发布点。默认要求目标为空。已有工程播种时预览与执行都加 `--seed`，须无已有身份且文档目录为空。
3. 授权后 `apply --approve DIGEST`。
4. 复验 `.docsconfig`、来源层级模板和文档根身份文件。
