# 共享工作流路由（Agent SSOT）

> **定位**：技能族名单与共享能力分工的唯一真源；本地 workflow / gates 只补技能差额。

**最后更新**: 2026-12-05

## 技能族

| 族 | 技能 | 推进契约 |
| --- | --- | --- |
| 语义族 | 全部 `/sdx-*`；docs-agent / docs-extract / docs-merge / docs-distill / docs-archive / docs-revise / docs-simplify / docs-indexing / docs-build | [写前澄清](../modules/core/collaboration/contracts/clarify.md) + [单元推进](../modules/core/collaboration/contracts/unit-cycle.md) |
| 轻流程 | docs-link / docs-tag / docs-install / agent-install / docs-upgrade / skill-upgrade | [轻流程动作](../modules/core/collaboration/contracts/light-flow.md) |

未绑定语义族协议的技能维持既有轻流程；同类参数确认型技能可按轻流程动作执行。

## 能力路由

| 任务 | 路由 |
| --- | --- |
| ontology schema、严格 SQLite/FTS、实体图、路径或 trust | [docs-ontology](docs-ontology/SKILL.md) |
| Agent 包组合发布、精确锁与制品摘要 | [agent-publish](agent-publish/SKILL.md) |
| 实体提取、五视角构建与导航 | [docs-build](docs-build/SKILL.md) / [docs-indexing](docs-indexing/SKILL.md) |
| 知识索引指南（`INDEX-GUIDE.md`） | [docs-indexing](docs-indexing/SKILL.md) |

## 能力分工

| 问题 | 唯一真源 | 本地差额 |
| --- | --- | --- |
| 写前要确认什么 | [modules/core/collaboration/contracts/clarify.md](../modules/core/collaboration/contracts/clarify.md) | 追加字段、路径、高风险 |
| 何时烤干、如何授权和推进 | [modules/core/collaboration/contracts/unit-cycle.md](../modules/core/collaboration/contracts/unit-cycle.md) | 当前对象、写后默认表、原子性 |
| 如何发现问题与逐问深挖 | [modules/core/collaboration/contracts/grilling.md](../modules/core/collaboration/contracts/grilling.md) | 业务检查问题 |
| 轻流程如何确认与完成 | [modules/core/collaboration/contracts/light-flow.md](../modules/core/collaboration/contracts/light-flow.md) | 参数、执行步骤、单元名称 |
| 如何检查读者与信息边界 | [modules/core/writing/contracts/audience.md](../modules/core/writing/contracts/audience.md) | 主读者、宜写/宜弱化、特殊允许区 |
| 写入前如何核对事实冲突 | [modules/knowledge/authoring/contracts/write-as-fact.md](../modules/knowledge/authoring/contracts/write-as-fact.md) | 技能自己的扫描范围、记录位置与失败分支 |
| 如何组织、精简和引用正文 | [modules/core/writing/contracts/simplify.md](../modules/core/writing/contracts/simplify.md) | 模板结构 |
| 未执行动作如何保存和勾销 | [todo.md](../modules/core/collaboration/contracts/todo.md) | 具体动作、依赖 |

共享正文不复制到各 skill。
