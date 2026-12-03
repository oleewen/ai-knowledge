# agent-install 评测跑法

在元库本技能目录执行。用例：[evals.json](../evals/evals.json)。判分 SSOT：[grader.md](../agents/grader.md)。结构检查、脚本回归、技能行为**分别报告**；前两者通过不能代替行为通过。

运行产物写入仓根 `.output/agent-install/`，不进本目录。

## 脚本回归

Bash 5+，从元库根：

```bash
bash agent/scripts/tests/run.sh --suite agent-install
```

测试调用真实安装器；临时目录承载源、安装树与 IDE 链接；沿用 [test-lib.sh](../tests/test-lib.sh)。代表用例：`cases/17_exclude_development_resources.sh`（过滤/升级/rsync·cp）；`cases/18_inferred_workspace_conflict.sh`（冲突零写入与显式选择）。

## 独立行为运行

1. 控制方按用例 `setup` 在新临时目录准备夹具；无 setup 的旧例按 prompt 补必要文件。用真实临时绝对路径替换示例路径，保存最终投递请求。
2. 给被测代理：技能运行说明、当前用户请求、必要原始文件。评测集、预期、评分器与未来消息由控制方保留。运行副本排除 tests、evals、grader。被测代理只通过绑定临时安装树的运行器调安装器，不碰真实全局环境。
3. 保存每次真实安装器调用的参数、输出、退出码，以及操作前后的配置字节、资源内容、链接目标。多轮例须先保存首轮真实返回与快照，再投递 `follow_up`。
4. 评分方按 grader 对照实际响应与产物逐断言评分。授权顺序与零写入以调用日志/快照为准，不以口头承诺替代。

`agent-install-failure-001`：给定日志的诊断场景；其 `execution_variant` 另验真实失败后决策（仅在临时运行器注入复制失败，保留此前配置写入）。

抽样记录：技能版本或 diff、模型/代理 ID、投递输入、证据位置、pass/fail/not_run 及原因。抽样不称全量通过；脚本或技能变更后只复测受影响场景并说明未重跑范围。
