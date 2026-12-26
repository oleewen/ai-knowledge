# 共享工作流路由（Agent SSOT）

> **定位**：技能族名单、意图分流与协作协议的唯一维护点；本地 workflow / gates 只补技能差额。完整命令清单见 [README.md](README.md)；总体设计见 [DESIGN.md](../DESIGN.md)。
> **边界**：路由只维护技能族与意图分流，不复制完整命令表、领域规则或协作协议全文。下表使用 41 个目标技能名，可点击入口仅指向现存目标包。

## 技能族

| 族 | 技能 | 推进契约 |
| --- | --- | --- |
| 语义族 | 全部 `sdx-*`；`kn-agent`、`kn-index`、`kn-tag`、`kn-extract`、`kn-distill`、`kn-archive`、`kn-build`、`kn-ontology`、`doc-merge`、`doc-revise`、`doc-simplify` | [写前澄清](../modules/core/collaboration/contracts/clarify.md) + [单元推进](../modules/core/collaboration/contracts/unit-cycle.md) + [决策收敛](../modules/core/collaboration/contracts/grilling.md) |
| 轻流程 | `agent-install`、`agent-upgrade`、`agent-repair`、`agent-remove`、`agent-publish`、`kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish`、`kb-link`、`kn-review`、`doc-review`、`sdx-decision`、`sdx-review` | [轻流程动作](../modules/core/collaboration/contracts/light-flow.md) |
| SDD | 规格驱动实施七技能 | [工程契约](../modules/core/engineering/sdd/README.md)与[安装组合](../README.md#sdd-安装组合) |

其余未绑定语义族协议的技能维持轻流程；同类参数确认型技能可按轻流程动作执行。只读审查入口不进入写入流程；Validation 与 Bootstrap 通过公开能力复用，不新增技能入口。

## 能力路由（意图 → 技能）

现行发现清单为 41 个目标技能。切换后不保留别名、兼容技能或转调入口。

| 任务 | 路由（目标技能名） |
| --- | --- |
| 追问需求与澄清分歧 | [grilling](grilling/SKILL.md) |
| 将已确认需求整理为 Feature 规格 | [to-spec](to-spec/SKILL.md) |
| 从规格拆出有依赖关系的工单 | [to-tickets](to-tickets/SKILL.md) |
| 实施单张已批准工单 | [implement](implement/SKILL.md) |
| 按依赖编排 Feature 工单与恢复执行 | [implement-spec](implement-spec/SKILL.md) |
| 用红绿循环验证行为 | [tdd](tdd/SKILL.md) |
| 审查变更与验收证据 | [code-review](code-review/SKILL.md) |
| ontology schema、严格 SQLite/FTS、实体图、路径或 trust | [kn-ontology](kn-ontology/SKILL.md) |
| Agent 包组合发布、精确锁与制品摘要 | [agent-publish](agent-publish/SKILL.md) |
| Agent 安装、升级、修复、卸载（包选择/预览/归属核对） | [agent-install](agent-install/SKILL.md)、[agent-upgrade](agent-upgrade/SKILL.md)、[agent-repair](agent-repair/SKILL.md)、[agent-remove](agent-remove/SKILL.md) |
| 实体提取、五视角构建与导航 | [kn-build](kn-build/SKILL.md)、[kn-index](kn-index/SKILL.md) |
| 知识索引指南（`INDEX-GUIDE.md`）与扫描基线 | [kn-index](kn-index/SKILL.md) |
| 知识生产：提取/蒸馏/归档/合并/修订/标记 | [kn-extract](kn-extract/SKILL.md)、[kn-distill](kn-distill/SKILL.md)、[kn-archive](kn-archive/SKILL.md)、[doc-merge](doc-merge/SKILL.md)、[doc-revise](doc-revise/SKILL.md)、[kn-tag](kn-tag/SKILL.md) |
| 文档入口、精简与只读表达审查 | [kn-agent](kn-agent/SKILL.md)、[doc-simplify](doc-simplify/SKILL.md)、[doc-review](doc-review/SKILL.md) |
| 知识库初始化/对齐/分级重置/发布与联邦关系 | [kb-install](kb-install/SKILL.md)、[kb-upgrade](kb-upgrade/SKILL.md)、[kb-reset](kb-reset/SKILL.md)、[kb-publish](kb-publish/SKILL.md)、[kb-link](kb-link/SKILL.md) |
| 第三方技能追新 | [agent-upgrade](agent-upgrade/SKILL.md) 的第三方来源策略 |
| SDX 交付、决策管理与跨阶段审查 | [sdx-domain-division](sdx-domain-division/SKILL.md)、[sdx-solution](sdx-solution/SKILL.md)、[sdx-analysis](sdx-analysis/SKILL.md)、[sdx-srs](sdx-srs/SKILL.md)、[sdx-prd](sdx-prd/SKILL.md)、[sdx-architecture](sdx-architecture/SKILL.md)、[sdx-fsd](sdx-fsd/SKILL.md)、[sdx-design](sdx-design/SKILL.md)、[sdx-test](sdx-test/SKILL.md)、[sdx-decision](sdx-decision/SKILL.md)、[sdx-review](sdx-review/SKILL.md) |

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
