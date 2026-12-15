# docs-build 评测跑法

判分语义见 [grader.md](../agents/grader.md)；用例见 [evals.json](../evals/evals.json)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-build
# 或在技能目录：
python3 -B -m unittest discover -s tests -v
```

覆盖：`validate-extraction.sh` / 生成器边界（断链、重复 ID、标记块、entities-only、层/视角校验等）。自然语言行为用例不由此命令执行。

## Agent 行为评测

按 `evals.json` 场景执行；检查实际行为与文件，不以复述规则代替通过。输出与证据要求以 grader 为准；未提供实际响应/轨迹时标 `not_run`。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | 参数向导、写前澄清、knowledge 路径、烤干与动作停顿 |
| should-not-trigger | 分流 docs-indexing / extract / archive / docs-ontology |
