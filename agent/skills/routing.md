# 共享工作流路由（Agent SSOT，目标态）

> **定位**：技能族名单、意图分流与协作协议的唯一维护点；本地 workflow / gates 只补技能差额。完整命令清单见 [README.md](README.md)；总体设计见 [DESIGN.md](../DESIGN.md)。
> **边界**：路由只维护技能族与意图分流，不复制完整命令表、领域规则或协作协议全文。

## 技能族

| 族 | 技能 | 推进契约 |
| --- | --- | --- |
| 语义族 | 全部 `/sdx-*`；docs-agent / docs-extract / docs-merge / docs-distill / docs-archive / docs-revise / docs-simplify / docs-indexing / docs-build / docs-ontology | [写前澄清](../modules/core/collaboration/contracts/clarify.md) + [单元推进](../modules/core/collaboration/contracts/unit-cycle.md) + [决策收敛](../modules/core/collaboration/contracts/grilling.md) |
| 轻流程 | docs-link / docs-tag / docs-install / agent-install / agent-publish / docs-upgrade / skill-upgrade | [轻流程动作](../modules/core/collaboration/contracts/light-flow.md) |

未绑定语义族协议的技能维持轻流程；同类参数确认型技能可按轻流程动作执行。Decision、Validation 与 Bootstrap 通过公开能力复用，不新增技能入口。

## 能力路由（意图 → 技能）

| 任务 | 路由 |
| --- | --- |
| ontology schema、严格 SQLite/FTS、实体图、路径或 trust | [docs-ontology](docs-ontology/SKILL.md) |
| Agent 包组合发布、精确锁与制品摘要 | [agent-publish](agent-publish/SKILL.md) |
| Agent 安装、升级与修复（包选择/预览/归属核对） | [agent-install](agent-install/SKILL.md) |
| 实体提取、五视角构建与导航 | [docs-build](docs-build/SKILL.md) / [docs-indexing](docs-indexing/SKILL.md) |
| 知识索引指南（`INDEX-GUIDE.md`） | [docs-indexing](docs-indexing/SKILL.md) |
| 知识生产：提取/蒸馏/归档/合并/修订/标记 | [docs-extract](docs-extract/SKILL.md) / [docs-distill](docs-distill/SKILL.md) / [docs-archive](docs-archive/SKILL.md) / [docs-merge](docs-merge/SKILL.md) / [docs-revise](docs-revise/SKILL.md) / [docs-tag](docs-tag/SKILL.md) |
| 文档入口与精简 | [docs-agent](docs-agent/SKILL.md) / [docs-simplify](docs-simplify/SKILL.md) |
| 知识库安装/升级/发布与联邦链接 | [docs-install](docs-install/SKILL.md) / [docs-upgrade](docs-upgrade/SKILL.md) / [docs-publish](docs-publish/SKILL.md) / [docs-link](docs-link/SKILL.md) |
| 第三方技能追新 | [skill-upgrade](skill-upgrade/SKILL.md) |
| SDX 交付 | [sdx-domains](sdx-domains/SKILL.md) / [sdx-solution](sdx-solution/SKILL.md) / [sdx-analysis](sdx-analysis/SKILL.md) / [sdx-feature](sdx-feature/SKILL.md) / [sdx-prd](sdx-prd/SKILL.md) / [sdx-architect](sdx-architect/SKILL.md) / [sdx-design](sdx-design/SKILL.md) / [sdx-test](sdx-test/SKILL.md) |

## 协作协议

| 主题 | 共享契约 |
| --- | --- |
| 协作流程与停点 | [gates.md](../modules/core/collaboration/contracts/gates.md) |
| 意图澄清 | [clarify.md](../modules/core/collaboration/contracts/clarify.md) |
| 单元推进与暂停/恢复 | [unit-cycle.md](../modules/core/collaboration/contracts/unit-cycle.md) |
| 决策挑战与收敛 | [grilling.md](../modules/core/collaboration/contracts/grilling.md) |
| 轻流程如何确认与完成 | [light-flow.md](../modules/core/collaboration/contracts/light-flow.md) |
| 授权与待办 | [todo.md](../modules/core/collaboration/contracts/todo.md) |
| 写入前核对事实冲突 | [write-as-fact.md](../modules/knowledge/authoring/contracts/write-as-fact.md) |
| 受众与精简 | [audience.md](../modules/core/writing/contracts/audience.md) / [simplify.md](../modules/core/writing/contracts/simplify.md) |
| SDX 决策与 ADR | [lifecycle.md](../modules/sdx/decision/contracts/lifecycle.md) |

## 交接与独立升级

- 技能只负责参数、交互、授权和薄编排；正式模板与规则归领域模块。
- 跨技能按意图、上下文和交付物契约交接；模块不得反向依赖 Skill；Skill 不得跨包访问私有实现或复制领域实现副本。
- 每个 Skill 声明直接依赖、能力与契约范围，独立发版；研发资源（tests/evals）不进入运行包；未执行评测不得算通过。
