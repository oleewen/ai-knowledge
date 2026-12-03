# docs-simplify 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。触发补充：[TRIGGER-EVAL.md](../evals/TRIGGER-EVAL.md)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-simplify
# 或：
python3 -m unittest discover -s agent/skills/docs-simplify/tests -v
```

覆盖：[eval_case.py](../tests/eval_case.py) 的逐轮交付、状态推进与快照（不调用模型、不判语义）。

## Agent 行为评测（摘要）

1. `init --suite … --case <ID> --run-dir <新目录>`；runtime/work 交被测代理，control 不交。
2. `next` → 只发当前 `message`/`workdir`/`skill_path`；等真实返回后 `record`；再 `next` 至 `done`。
3. 独立评分方读完整用例、响应、控制记录与快照；缺证据标 `not_run`。

参数见 `python3 tests/eval_case.py --help`（相对技能目录）。结构/驱动通过 ≠ 行为通过；产物放仓根 `.output/docs-simplify/`。
