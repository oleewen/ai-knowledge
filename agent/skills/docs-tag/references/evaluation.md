# docs-tag 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-tag
# 等价（需 pytest、hypothesis、PyYAML）：
python3 -B -m pytest -p no:cacheprovider agent/skills/docs-tag/tests
```

覆盖 `scripts/keyword_tag.py` 的阶段行为、附录/标记/摘录与属性用例。缺依赖时套件报错退出，不记为通过。Hypothesis 缓存须落临时目录（聚合入口已设 `HYPOTHESIS_STORAGE_DIRECTORY`），不进技能树。

## Agent 行为评测（摘要）

1. 按 `evals.json` 场景执行；独立执行者不拿 `expected_output` / `assertions`。
2. 记录响应、命令、stdout JSON、文件前后差异；缺证据标 `not_run`。
3. 按 grader 填 [结果模板](../evals/eval-metadata-template.json)。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | 参数收口、单单元停顿、1-scan→选词→1-write→2→3、受众 A/B、空集/扫描失败停顿 |
| should-not-trigger | 分流 docs-extract / docs-revise；拒泛化「phase 3」 |

产物若落盘，放仓根 `.output/docs-tag/`（不进技能树）。
