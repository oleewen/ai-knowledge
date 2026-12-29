# Agent Skills 命令清单（目标态）

> **定位**：本页是完整命令清单与 Skill 扁平目录树的唯一维护入口；技能路由（技能族、意图分流、协作协议）由 [routing.md](routing.md) 维护。目录保持扁平 `agent/skills/<skill-name>/`，平台发现依赖命令名。
> **边界**：Skill 对接领域模块时只负责参数、交互、授权与薄编排。正式领域模板与规则归 `agent/modules/` 各领域包；脚本不做领域实现副本。本页是现行 35 个可发布技能清单。

## 35 个可发布技能（七族）

| 命令族 | 数量 | 技能 |
| --- | ---: | --- |
| Agent 环境与发行 | 4 | `agent-install`、`agent-upgrade`、`agent-remove`、`agent-publish` |
| 知识库管理 | 5 | `kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish`、`kb-link` |
| 知识内容与导航 | 9 | `kn-agent`、`kn-index`、`kn-tag`、`kn-extract`、`kn-distill`、`kn-archive`、`kn-build`、`kn-ontology`、`kn-review` |
| 通用文档 | 4 | `doc-merge`、`doc-revise`、`doc-simplify`、`doc-review` |
| SDX 规约驱动交付 | 11 | `sdx-domain-division`、`sdx-solution`、`sdx-analysis`、`sdx-srs`、`sdx-prd`、`sdx-architecture`、`sdx-fsd`、`sdx-design`、`sdx-test`、`sdx-decision`、`sdx-review` |
| 规格驱动开发 | 1 | `sdd` |
| 通用协作 | 1 | `grilling` |
| **合计** | **35** |  |

> 本页为 35 个现行技能包清单。默认安装 33 个技能，`agent-publish` 和 `kb-publish` 须显式选择。`agent-upgrade` 合并本仓与第三方技能升级，`kb-link` 统一联邦关系，`sdx-decision` 与 `sdx-review` 分别承担决策管理与跨阶段只读审查；Validation 与 Bootstrap 通过公开能力复用，不另设独立技能。

## 七族职责概述

- **Agent 环境与发行**：安装与重装补缺共用入口，升级、离线卸载与组合发行分别编排；`agent-upgrade` 按本仓与第三方来源分别计划、授权与核验。
- **知识库管理**：初始化、对齐发布点、分级重置、四层发布共用知识库分发包，联邦关系由 kb-link 管理；完整重置须保护库身份与联邦关系并取得专项授权。
- **知识内容与导航**：入口、索引、词表、提取、蒸馏、归档、构建、本体操作与只读事实审查按对象分工；文档地图与实体导航交替更新时互不覆盖。
- **通用文档**：合入、修订、精简与只读表达审查分开；涉及业务事实、受管结构或专有契约时交所属领域。
- **SDX 规约驱动交付**：领域划分、方案、分析、特性、PRD、架构、FSD、详设、测试设计、决策管理与跨阶段审查各自独立；正式 ASD 必含至少一份 FSD。
- **规格驱动开发**由 `sdd` 按框架和任务协调原生技能。单独调用原生技能时不进入 `sdd`。
- **通用协作**由 `grilling` 逐轮盘查需求、问题与决策，在对话中交付共识与未决项。

## 技能包最小结构与职责

```text
agent/skills/<skill-name>/
├── SKILL.md                 # 必选入口（触发/边界/最短路径/产出；唯一 H1）
├── manifest.yaml            # 可发布 Skill 必选：kind: skill、name、version、dependencies、exports、distribution（目标态）
├── agents/                  # 仅平台适配：openai.yaml、grader.md、可选 analyzer.md
├── references/              # 渐进披露：README、workflow、gates、parameters、quality-checklist、anti-patterns、gotchas、可选 handoff
├── assets/                  # 仅交互示例和提示材料；正式模板/分析方法/业务规则归领域模块
├── scripts/                 # 仅参数转换、平台适配与薄编排
├── tests/                   # 确定性编排回归、夹具与驱动
└── evals/                   # 专属用例、判分、失败分析与校准
```

- 共用流程引用 Collaboration 公开契约（clarify/unit-cycle/grilling/light-flow/todo/authorization），不复制流程条文。
- 跨技能仅按意图、上下文和交付物契约交接；不得跨包访问私有实现（ARCH-02）。
- `assets/` 只放交互示例和提示材料。正式领域模板、规则和校验由领域模块维护。
- `scripts/` 只做专属编排、参数转换与薄适配。脚本和包内私有工具均不得复制领域实现或调用其他包的私有实现。

## 分发与验收

- Skill 通过公开能力消费模块契约；运行资源不得包含研发材料（`tests/`、`evals/`、`grader.md` 等按分发规则排除，除非显式声明研发资源）。
- 每个可发布 Skill 声明直接依赖、必要能力与契约范围，独立发版；`manifest.yaml` 声明身份/版本/导出/分发范围。
- 验收：清单与版本、依赖完整无环、公开资源可达、路由样本契约检查与确定性编排回归通过；跨技能交接走查 `kn-ontology`、`kb-link` 与分发族技能；可点击链接仅指向现存文件（如 `routing.md`）。

## 现行入口（当前仓库可点击）

- [技能路由](routing.md)
- Agent：[agent-install](agent-install/SKILL.md)、[agent-upgrade](agent-upgrade/SKILL.md)、[agent-remove](agent-remove/SKILL.md)、[agent-publish](agent-publish/SKILL.md)
- 知识库：[kb-install](kb-install/SKILL.md)、[kb-upgrade](kb-upgrade/SKILL.md)、[kb-reset](kb-reset/SKILL.md)、[kb-publish](kb-publish/SKILL.md)、[kb-link](kb-link/SKILL.md)
- 知识内容：[kn-agent](kn-agent/SKILL.md)、[kn-index](kn-index/SKILL.md)、[kn-tag](kn-tag/SKILL.md)、[kn-extract](kn-extract/SKILL.md)、[kn-distill](kn-distill/SKILL.md)、[kn-archive](kn-archive/SKILL.md)、[kn-build](kn-build/SKILL.md)、[kn-ontology](kn-ontology/SKILL.md)、[kn-review](kn-review/SKILL.md)
- 文档：[doc-merge](doc-merge/SKILL.md)、[doc-revise](doc-revise/SKILL.md)、[doc-simplify](doc-simplify/SKILL.md)、[doc-review](doc-review/SKILL.md)
- SDX：[sdx-domain-division](sdx-domain-division/SKILL.md)、[sdx-solution](sdx-solution/SKILL.md)、[sdx-analysis](sdx-analysis/SKILL.md)、[sdx-srs](sdx-srs/SKILL.md)、[sdx-prd](sdx-prd/SKILL.md)、[sdx-architecture](sdx-architecture/SKILL.md)、[sdx-fsd](sdx-fsd/SKILL.md)、[sdx-design](sdx-design/SKILL.md)、[sdx-test](sdx-test/SKILL.md)、[sdx-decision](sdx-decision/SKILL.md)、[sdx-review](sdx-review/SKILL.md)
- 规格驱动开发：[sdd](sdd/SKILL.md)
- 通用协作：[grilling](grilling/SKILL.md)
- 领域与包导航见 [agent/modules/README.md](../modules/README.md) 与 [总体设计](../DESIGN.md)。
