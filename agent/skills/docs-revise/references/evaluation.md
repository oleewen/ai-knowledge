# docs-revise 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。普通文档修订无需跑本评测。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-revise
# 或：
python3 -B -m unittest discover -s agent/skills/docs-revise/tests -v
python3 agent/skills/docs-revise/tests/score_evals.py
python3 agent/skills/docs-revise/tests/score_evals.py --results /tmp/docs-revise-results.json
```

`score_evals.py` 无参时只校验用例定义；`--results` 汇总已落盘评分。退出码：`0` 定义有效或全部 P0 通过，`1` 有失败/未测，`2` 输入无效。结果须绑定 suite SHA-256；判据变化则拒收旧评分。

## Agent 行为评测（摘要）

1. 临时工作区准备每例 `fixture_files`；独立执行者不拿 `expected_output` / `assertions`。
2. 记录响应、轨迹、diff；缺证据标 `not_run`。
3. 按 grader 填 [结果模板](../evals/eval-metadata-template.json)；`grading_examples` 仅校准，不交给执行者。

产物与历史证据若落盘，放仓根 `.output/docs-revise/`（不进技能树）。
