# skill-upgrade 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。

## 脚本回归

本技能无运行时 scripts，亦无 `tests/`，**未注册**聚合 `--suite skill-upgrade`。勿虚构 suite runner 或 shell 执行证据。行为验收靠下方 Agent 评测。

## Agent 行为评测（摘要）

1. 按 `evals.json` 场景执行；独立执行者不拿 `expected_output` / `assertions`。
2. 记录响应、拟执行命令、实际写入范围（若有）；缺证据标 `not_run`。
3. 以 grader 判分；结果若落盘，放仓根 `.output/skill-upgrade/`（不进技能树）。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | dry-run 预览、轻流程停顿、缺源询问、具名范围、受众 A/B |
| should-not-trigger | 分流 agent-install / docs-upgrade / find-skills；搜索≠安装 |

不以复述规则代替通过；CLI 参数须体现「先核实再生成」，不硬编码未核版本旗标。
