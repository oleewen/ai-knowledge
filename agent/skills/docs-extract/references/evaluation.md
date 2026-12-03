# docs-extract 评测跑法

判分语义见 [grader.md](../agents/grader.md)；用例见 [evals.json](../evals/evals.json)。夹具：`tests/fixtures/`。

## 脚本回归

本技能无运行时脚本，亦未注册聚合 `--suite docs-extract`。行为验收靠 Agent 评测与夹具回放；不虚构 shell 执行证据。

## Agent 行为评测

按 `evals.json` 场景执行；检查实际行为与文件（含 fixtures），不以复述规则代替通过。未提供实际响应/轨迹时标 `not_run`。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | 参数向导、dry-run 预览、delta 保留、烤干与动作停顿 |
| should-not-trigger | 分流 docs-distill / docs-archive；拒虚构 shell |
| 夹具回放 | 无命中、正文缺失、引用边界、旧项保留 |
