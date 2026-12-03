# docs-distill 评测跑法

判分语义见 [grader.md](../agents/grader.md)；用例见 [evals.json](../evals/evals.json)。触发补充：[TRIGGER-EVAL.md](../evals/TRIGGER-EVAL.md)、[trigger-eval.json](../evals/trigger-eval.json)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-distill
# 或在技能目录：
python3 -B -m unittest discover -s tests -v
```

覆盖：`run-docs-distill.sh` 参数/层/槽位前置、路径逃逸、契约缺失硬停、dry-run 与正式模式均不由脚本写 overview。自然语言行为用例不由此命令执行。

## Agent 行为评测

按 `evals.json` 场景执行；检查实际行为与文件，不以复述规则代替通过。未提供实际响应/轨迹时标 `not_run`。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | 参数向导、契约闭合、全量 dry-run/写入、烤干与动作停顿 |
| should-not-trigger | 分流 docs-extract / docs-archive / docs-indexing；拒 `--since` / DISTILL-LOG |
