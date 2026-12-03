# skill-upgrade 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| lock 有记录就断言存在更新 / 已经最新 | 本地记录仅证明已登记；远端须检查，见 [workflow](workflow.md) |
| 网络/认证失败就当来源失效并换源 | 标检查失败，保留原来源 |
| 用户只选部分技能却跑全量 update | 先核实选择能力；不能限范围则停在计划 |
| 把编排层 dry-run 原样传给 CLI | dry-run 是编排模式；CLI 参数另行核实 |
| 补源安装后又无条件全量 update | 只执行计划中尚未完成的动作 |
| 同名或知名 owner 直接安装 | 核对来源证据；候选仍须用户确认 |
| 目录名与本仓技能相同就排除生态项 | 用安装来源或软链目标判定归属 |
| 用本技能同步本仓 Agent 树 | [agent-install](../../agent-install/SKILL.md) |
| 用本技能升级知识库模板 | [docs-upgrade](../../docs-upgrade/SKILL.md) |
| 搜索许可当成安装许可 | [gates](gates.md)：搜索 ≠ 安装 |
| 虚构聚合 suite / 技能内 tests/run.sh | 本技能无脚本回归；见 [evaluation](evaluation.md) |
