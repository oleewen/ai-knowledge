# 共享工作流路由（Agent SSOT）

> **定位**：本页统一维护技能族、意图分流与协作协议，各技能只补充差异。源码中的完整命令清单见同目录 `README.md`，总体设计见 `../DESIGN.md`。
> **边界**：共 35 个可发布技能，默认安装 33 个。`agent-publish` 和 `kb-publish` 须显式选择。下表只链接默认安装提供的入口。

## 技能族

| 族 | 技能 | 推进契约 |
| --- | --- | --- |
| 语义族 | 全部 `sdx-*`；`kn-agent`、`kn-index`、`kn-tag`、`kn-extract`、`kn-distill`、`kn-archive`、`kn-build`、`kn-ontology`、`doc-merge`、`doc-revise`、`doc-simplify` | [逐问澄清](../modules/core/collaboration/interaction/questioning/contract.md) + [阶段推进](../modules/core/collaboration/workflow/model/contract.md) + [决策收敛](../modules/core/collaboration/interaction/grilling/contract.md) |
| 轻流程 | `agent-install`、`agent-upgrade`、`agent-remove`、`agent-publish`、`kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish`、`kb-link`、`kn-review`、`doc-review`、`sdx-decision`、`sdx-review` | [轻流程动作](../modules/core/collaboration/workflow/light-flow/contract.md) |
| 只读盘查 | `grilling` | [决策挑战与收敛](../modules/core/collaboration/interaction/grilling/contract.md)，单独调用不启动文档写入流程 |

未列入上表的技能维持轻流程；同类参数确认型技能可按轻流程动作执行。只读审查入口不进入写入流程；Validation 与 Bootstrap 通过公开能力复用，不新增技能入口。

## 能力路由（意图 → 技能）

技能按现行名称调用，不保留别名或转调入口。

| 任务 | 路由（目标技能名） |
| --- | --- |
| 独立盘查需求、问题或决策 | [grilling](grilling/SKILL.md) |
| 规格驱动开发（含组合调用 `@sdd @grilling`） | [sdd](sdd/SKILL.md) |
| ontology schema、严格 SQLite/FTS、实体图、路径或 trust | [kn-ontology](kn-ontology/SKILL.md) |
| Agent 包组合发布、精确锁与制品摘要 | `agent-publish`（显式安装） |
| Agent 安装或重装补缺、升级、离线卸载（包选择/预览/归属核对） | [agent-install](agent-install/SKILL.md)、[agent-upgrade](agent-upgrade/SKILL.md)、[agent-remove](agent-remove/SKILL.md) |
| 实体提取、五视角构建与导航 | [kn-build](kn-build/SKILL.md)、[kn-index](kn-index/SKILL.md) |
| 知识索引指南（`INDEX-GUIDE.md`）与扫描基线 | [kn-index](kn-index/SKILL.md) |
| 知识生产：提取/蒸馏/归档/合并/修订/标记 | [kn-extract](kn-extract/SKILL.md)、[kn-distill](kn-distill/SKILL.md)、[kn-archive](kn-archive/SKILL.md)、[doc-merge](doc-merge/SKILL.md)、[doc-revise](doc-revise/SKILL.md)、[kn-tag](kn-tag/SKILL.md) |
| 只读核查知识事实、归属、关系与来源 | [kn-review](kn-review/SKILL.md) |
| 文档入口、精简与只读表达审查 | [kn-agent](kn-agent/SKILL.md)、[doc-simplify](doc-simplify/SKILL.md)、[doc-review](doc-review/SKILL.md) |
| 知识库初始化/对齐/分级重置/发布与联邦关系 | [kb-install](kb-install/SKILL.md)、[kb-upgrade](kb-upgrade/SKILL.md)、[kb-reset](kb-reset/SKILL.md)、`kb-publish`（显式安装）、[kb-link](kb-link/SKILL.md) |
| 第三方技能追新 | [agent-upgrade](agent-upgrade/SKILL.md) 的第三方来源策略 |
| SDX 交付、决策管理与跨阶段审查 | [sdx-domain-division](sdx-domain-division/SKILL.md)、[sdx-solution](sdx-solution/SKILL.md)、[sdx-analysis](sdx-analysis/SKILL.md)、[sdx-srs](sdx-srs/SKILL.md)、[sdx-prd](sdx-prd/SKILL.md)、[sdx-architecture](sdx-architecture/SKILL.md)、[sdx-fsd](sdx-fsd/SKILL.md)、[sdx-design](sdx-design/SKILL.md)、[sdx-test](sdx-test/SKILL.md)、[sdx-decision](sdx-decision/SKILL.md)、[sdx-review](sdx-review/SKILL.md) |

## 协作协议

源码中可从 `../modules/core/collaboration/` 查阅完整的写前澄清（`interaction/clarification/contract.md`）、单元推进（`workflow/cycle/contract.md`）和待办（`session/todo/contract.md`）契约。

| 主题 | 共享契约 |
| --- | --- |
| 协作流程与停点 | [流程模型](../modules/core/collaboration/workflow/model/contract.md) |
| 澄清问题 | [提问](../modules/core/collaboration/interaction/questioning/contract.md) |
| 单元推进与暂停/恢复 | [授权与基线复核](../modules/core/collaboration/interaction/authorization/contract.md) |
| 决策挑战与收敛 | [烤干](../modules/core/collaboration/interaction/grilling/contract.md) |
| 轻流程如何确认与完成 | [轻流程动作](../modules/core/collaboration/workflow/light-flow/contract.md) |
| 授权与待办 | [授权范围](../modules/core/collaboration/interaction/authorization/contract.md)，未闭合事项保留验收条件 |
| 写入前核对事实冲突 | 知识正文写入前须闭合冲突，源码详见 `../modules/knowledge/authoring/contracts/write-as-fact.md` |
| 受众与精简 | [audience.md](../modules/core/writing/contracts/audience.md) / [simplify.md](../modules/core/writing/contracts/simplify.md) |
| SDX 决策与 ADR | [lifecycle.md](../modules/sdx/decision/contracts/lifecycle.md) |

## 交接与独立升级

- 技能对接领域模块时只负责参数、交互、授权和薄编排。正式领域模板与规则归领域模块。
- 跨技能按意图、上下文和交付物契约交接；模块不得反向依赖 Skill；Skill 不得跨包访问私有实现或复制领域实现副本。
- 每个 Skill 声明直接依赖、能力与契约范围，独立发版；研发资源（tests/evals）不进入运行包；未执行评测不得算通过。
