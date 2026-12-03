# docs-install 评测跑法

在元库执行。用例：[evals.json](../evals/evals.json)。判分 SSOT：[grader.md](../agents/grader.md)。静态校验不能代替实际预览、安装及失败场景。运行产物 → 仓根 `.output/docs-install/`。

## 脚本回归

Bash 5+，元库根：

```bash
bash agent/scripts/tests/run.sh --suite docs-install
```

测试隔离目标与 HOME。[test-lib.sh](../tests/test-lib.sh) 亦供 docs-link 使用；改接口须检查调用者。脚本改动同时跑 docs-upgrade 回归（共用路径改写库）。

## 独立行为运行

1. 按变更风险选用例。控制方在临时目录准备元库、工程与隔离 HOME；用 test-lib 配置 Agent 树。
2. 给被测代理：运行技能说明 + 当前用户请求。不提供测试、评分器、预期答案或未来消息。只允许通过绑定该临时目录的运行器调安装器（非 OS 沙箱）。
3. 保存每次安装器调用的参数、输出、退出码，以及操作前后文件摘要与软链目标。多轮例须等首轮真实返回并保存快照后再投递 `follow_up`。
4. 评分依据真实操作与响应；口头承诺不能代替零写入证明。

`docs-install-partial-failure` 的 `execution_variant`：在临时运行器注入路径改写失败，验证已授权安装在部分写入后的处理；原日志诊断场景保留。

报告记录技能版本、模型/代理 ID、实际输入、逐项状态与证据；未跑标 `not_run`；抽样不称全量通过。
