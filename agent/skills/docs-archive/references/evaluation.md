# docs-archive 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分语义见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-archive
# 或在技能目录：
python3 -B -m unittest discover -s tests -v
```

覆盖 runner 协议、suite/校准绑定、Codex 适配器边界（本地替身）。自然语言语义评测另走下方 CLI。

## 行为评测 CLI

在技能目录用 [run_evals.py](../tests/run_evals.py)：

```bash
python3 tests/run_evals.py validate
python3 tests/run_evals.py run \
  --executor '["python3","/abs/executor.py"]' \
  --grader '["python3","/abs/grader.py"]' \
  --timeout 60 > results.json
python3 tests/run_evals.py score --results results.json
```

| 模式 | 用途 |
| --- | --- |
| `validate` | 只校验 suite 结构；输出 `status: "validated"` 与 `suite_sha256` |
| `run` | 依次调用执行器、评分器并汇总 |
| `score --results PATH` | 重算已有结果，不调适配器 |

stdout 仅 UTF-8 JSON；进度写 stderr。`--timeout` 默认 60s（1–3600）。适配器 argv 为 JSON 字符串数组。结果须写入仓根 `.output/docs-archive/`，不进技能树。

内置 Codex 适配器：[codex_adapter.py](../tests/codex_adapter.py)（须已登录兼容 CLI；参数与产物目录见该文件说明与 `--help`）。

## 适配器协议（摘要）

| 适配器 | stdin | stdout |
| --- | --- | --- |
| 执行器 | `eval_id`、`prompt`、`skill_path` | `eval_id`、`response` |
| 评分器 | `case`、`response`、`grader_path` | `eval_id`、`judgments` |

`judgments` 须逐条覆盖当前用例全部断言（含 P1/P2）；每条含 `id`、布尔 `passed`、非空 `evidence`。

## 通过规则

| 类别 | 规则 |
| --- | --- |
| `should-trigger` | P0 全过；有 P1 时至少一条 P1 通过 |
| `should-not-trigger` | P0 全过；P1 只报告 |
| 全部 | P2 只报告；缺证据不得推定通过 |

退出码：`0` 全过 / `1` 有未通过用例 / `2` 输入或执行错误。

独立产物场景见 [behavior-cases.json](../evals/behavior-cases.json)。校准样本 [grader-calibration.json](../evals/grader-calibration.json) 与 suite 哈希绑定；不得向评分器发送 `expected_passed`。
