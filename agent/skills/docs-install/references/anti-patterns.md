# docs-install 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)；停点见 [gates.md](gates.md)。

| 误用 | 正确落点 |
| --- | --- |
| 用 `--force` 重装来「修」已有正文或路径 | [docs-upgrade](../../docs-upgrade/SKILL.md) |
| 用本技能安装 Agent 树或 IDE 软链 | [agent-install](../../agent-install/SKILL.md) |
| 用本技能做联邦槽位登记/修复 | [docs-link](../../docs-link/SKILL.md) |
| 用本技能追新第三方生态 skills | [skill-upgrade](../../skill-upgrade/SKILL.md) |
| 想保留 `KNOWLEDGE_TYPE` 却走 knowledge 重装代替局部改配置 | 先澄清配置目标；config 重写会去掉类型键，见 [gates](gates.md) |
| 缺 Perl 时改切 `--scope=config` 绕过 knowledge 预检 | 先补 Perl；config 与 knowledge 目标不同 |
| 把 `WORK_SPACE` 塞进 `.docsconfig` 或绕过建联路径校验 | 工作区在 Agent `configs`；路径契约见 knowledge-governance |
| 仅有知识库授权却去改全局 Agent 环境 | 改 Agent 须单独授权 agent-install |
