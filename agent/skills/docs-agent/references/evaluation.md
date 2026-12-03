# docs-agent 评测跑法

判分语义见 [grader.md](../agents/grader.md)；用例见 [evals.json](../evals/evals.json)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-agent
```

覆盖：`validate-guide.sh` 单文件选择、缺 Index / 缺所选文件失败、`--strict` 升警告为失败、非法 `--output`。

## Agent 行为评测

按 `evals.json` 场景执行；输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。未提供实际响应/轨迹时标 `not_run`，不推定通过。

| 场景族 | 关注点 |
| --- | --- |
| should-trigger | 参数向导、写前澄清、单单元停顿、INDEX 驱动、受众烤干 |
| should-not-trigger | 分流 docs-indexing / sdx-solution，不误揽 |
| 单文件校验 | 安装路径可调；`--output readme` 不要求 AGENTS |
