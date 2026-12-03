# docs-merge 评测跑法

本文供元库维护者使用；评测驱动不随技能运行资源安装。判分见 [grader.md](../agents/grader.md)；用例 SSOT：[evals.json](../evals/evals.json)。夹具：[tests/fixtures/](../tests/fixtures/)（含故意错误内容，仅隔离评测）。

## 脚本回归

```bash
bash agent/scripts/tests/run.sh --suite docs-merge
# 或：
python3 -m unittest discover -s agent/skills/docs-merge/tests -v
python3 agent/skills/docs-merge/tests/evaluate.py validate
```

覆盖：路径隔离、夹具边界、快照/只读、三态计分与 prepare/verify 契约。自然语言行为不由此自动执行。

## 行为评测（摘要）

| 行为族 | 用例 ID（见 evals） |
| --- | --- |
| 预览、清点、单元停顿、正式授权 | 1、4、8、9、13 |
| 内联/缺参/路径/格式 | 2、5、17–19、24、25、28 |
| 落位与切分 | 10、20、21、30 |
| 围栏/frontmatter/未闭合 | 11、23 |
| 逐项决议与冲突 | 3、14、15、31 |
| 并发基线 / 受众 / 分流 | 16、6、`merge-audience-001`、7、26、27 |
| 暂停恢复不升级正式 | 32 |

手工回放：`evaluate.py prepare --case <id> --output <新目录>` → 独立执行代理只拿 `workspace/` + `request.md` → 独立评分后 `evaluate.py verify --run … --executed --review …`。细节与退出码见 `evaluate.py --help`。缺证据标 `not_run`；文件检查通过不自动判行为通过。
