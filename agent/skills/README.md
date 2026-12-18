# Agent Skills 命令清单（目标态）

> **定位**：本页是完整命令清单与 Skill 扁平目录树的唯一维护入口；技能路由（技能族、意图分流、协作协议）由 [routing.md](routing.md) 维护。目录保持扁平 `agent/skills/<skill-name>/`，平台发现依赖命令名。
> **边界**：Skill 只负责参数、交互、授权与薄编排；正式模板与领域规则归 `agent/modules/` 各领域包；脚本不做领域实现副本。本页描述目标态，现有命令仍可按当前实现运行。

## 34 个可发布技能（五族）

| 命令族 | 数量 | 技能 |
| --- | ---: | --- |
| Agent 环境与发行 | 5 | `agent-install`、`agent-upgrade`、`agent-repair`、`agent-remove`、`agent-publish` |
| 知识库管理 | 5 | `kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish`、`kb-link` |
| 知识内容与导航 | 9 | `kn-agent`、`kn-index`、`kn-tag`、`kn-extract`、`kn-distill`、`kn-archive`、`kn-build`、`kn-ontology`、`kn-review` |
| 通用文档 | 4 | `doc-merge`、`doc-revise`、`doc-simplify`、`doc-review` |
| SDX 规约驱动交付 | 11 | `sdx-domain-division`、`sdx-solution`、`sdx-analysis`、`sdx-feature`、`sdx-prd`、`sdx-architecture`、`sdx-function-spec`、`sdx-design`、`sdx-test`、`sdx-decision`、`sdx-review` |
| **合计** | **34** |  |

> 本页为 34 个目标技能包清单。现有 26 个命令目录仍按当前实现运行，切换到目标名时直接替换、不保留别名或兼容技能；`coverage.md` 式的旧入口去向仅用于迁移核对。`agent-upgrade` 合并本仓与第三方技能升级，`kb-link` 统一联邦关系，`sdx-decision` 与 `sdx-review` 分别承担决策管理与跨阶段只读审查；Validation 与 Bootstrap 通过公开能力复用，不另设独立技能。

## 五族职责概述

- **Agent 环境与发行**：安装、升级、修复、卸载与组合发行分别编排；`agent-upgrade` 按本仓与第三方来源分别计划、授权与恢复。
- **知识库管理**：初始化、对齐发布点、分级重置、四层发布与联邦关系管理各自独立；完整重置须保护库身份与联邦关系并取得专项授权。
- **知识内容与导航**：入口、索引、词表、提取、蒸馏、归档、构建、本体操作与只读事实审查按对象分工；文档地图与实体导航交替更新时互不覆盖。
- **通用文档**：合入、修订、精简与只读表达审查分开；涉及业务事实、受管结构或专有契约时交所属领域。
- **SDX 规约驱动交付**：领域划分、方案、分析、特性、PRD、架构、FUNCTION、详设、测试设计、决策管理与跨阶段审查各自独立；正式 ASD 必含至少一份 FUNCTION。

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
- `assets/` 只放交互示例和提示材料；正式模板/规则/校验由领域模块维护。
- `scripts/` 只做专属编排、参数转换与薄适配，禁止内嵌领域实现副本或回调其它模块私有实现。

## 分发与验收

- Skill 通过公开能力消费模块契约；运行资源不得包含研发材料（`tests/`、`evals/`、`grader.md` 等按分发规则排除，除非显式声明研发资源）。
- 每个可发布 Skill 声明直接依赖、必要能力与契约范围，独立发版；`manifest.yaml` 声明身份/版本/导出/分发范围。
- 验收：清单与版本、依赖完整无环、公开资源可达、确定性编排回归与行为评测分离（未运行评测标 `NOT_RUN`）；跨技能交接走查 `kn-ontology`、`kb-link` 与分发族技能；可点击链接仅指向现存文件（如 `routing.md`）。

## 现有入口（当前仓库可点击）

- 需求与问题跟踪：使用工程根 `.sdd/feature-<feature>/`（会话目录外只写路径模式，不引用具体文件）。
- [技能路由](routing.md)
- 领域与包导航见 [agent/modules/README.md](../modules/README.md) 与 [总体设计](../DESIGN.md)。
