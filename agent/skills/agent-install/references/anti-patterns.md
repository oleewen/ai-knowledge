# agent-install 反模式

误用 → 正确落点。症状排障见 [gotchas.md](gotchas.md)；停点条文见 [gates.md](gates.md)。

| 误用 | 正确落点 |
| --- | --- |
| 用本技能初始化知识库或写 `.docsconfig` | [docs-install](../../docs-install/SKILL.md) |
| 用本技能升级第三方生态 skills（`npx skills` 等） | [skill-upgrade](../../skill-upgrade/SKILL.md) |
| 把 dry-run 预览当成已安装交付 | 预览 ≠ 实跑；无实跑 `C` 不宣称已安装，见 [workflow](workflow.md) |
| 双轨装机先跑 docs-install 再装 Agent 树 | 先本技能实体树 + `WORK_SPACE`，再 docs-install；`bootstrap.sh` both 亦同序 |
| 在安装副本里跑 `tests/` / `evals/` 并当维护完成 | 研发资源不安装；回 `--meta` 元库本目录维护 |
| 把 `--target` 工程目录当成实体树或 workspace | 实体树固定 `$HOME/.agents`；workspace 用 `--workspace` 或推断流程 |
