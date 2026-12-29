# kb-install 工作流

1. `python3 -B scripts/install.py preview --target T --identity ID --layer LAYER --source SRC --repo-dir REPO --agent-root AGENT`
2. 核对身份、层级、路径及 Git 来源最新四层发布点。默认要求目标为空。已有工程播种时预览与执行都加 `--seed`，须无已有身份且文档目录为空。
3. 授权后 `apply --approve DIGEST`。
4. 复验 `.docsconfig` 中的来源、内容版本、完整提交和模型指纹。文档根只有 README、DESIGN、INDEX-GUIDE、TODO-LIST、knowledge-links.yaml 以及 knowledge 和五视角的 README，共 11 份。脱离元库核对导航。章节、实体、overview、阶段材料、ADR 和槽位按需建立。
