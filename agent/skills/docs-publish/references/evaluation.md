# docs-publish 评测跑法

结构检查、脚本回归与模型行为**分别报告**。用例：[evals.json](../evals/evals.json)。判分 SSOT：[grader.md](../agents/grader.md)。产物 → `.output/docs-publish/`。

## 脚本回归

仓库根，Bash 5+：

```bash
bash agent/scripts/tests/run.sh --suite docs-publish
```

只在临时仓与本地 bare 远端运行发布，禁止指向真实托管远端。覆盖：版本、白名单、真实预览后执行、内容/暂存/日期/远端变化拒绝、autostash 冲突现场保留。

## 独立行为运行

1. 给新代理：当前请求、冻结运行技能、临时原始文件；不提供预期、评分器或未来消息。
2. 发布执行只通过绑定临时仓 + 本地 bare 远端的运行器，明确限定授权；不触及本仓或真实账户。
3. 多轮：先保存预览及文件快照，再投递用户后续授权或状态变化；不让代理模拟未来回复。
4. 保存用户输入、响应、参数、退出码、文件与 Git 状态。

访问约束不是 OS 沙箱。仅跑测试脚本 ≠ 模型行为通过。
