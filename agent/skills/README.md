# Agent Skills 命令清单（目标态）

> **定位**：本页是完整命令清单与 Skill 扁平目录树的唯一维护入口；技能路由（技能族、意图分流、协作协议）由 [routing.md](routing.md) 维护。目录保持扁平 `agent/skills/<skill-name>/`，平台发现依赖命令名。
> **边界**：Skill 只负责参数、交互、授权与薄编排；正式模板与领域规则归 `agent/modules/` 各领域包；脚本不做领域实现副本。本页描述目标态，现有命令仍可按当前实现运行。

## 26 个可发布技能（六类）

| 类别 | 数量 | 技能 |
| --- | ---: | --- |
| 分发 | 6 | `agent-install`、`agent-publish`、`skill-upgrade`、`docs-install`、`docs-upgrade`、`docs-publish` |
| 文档写作 | 2 | `docs-agent`、`docs-simplify` |
| 知识库联邦与检索导航 | 3 | `docs-link`、`docs-ontology`、`docs-indexing` |
| 知识生产维护 | 7 | `docs-extract`、`docs-distill`、`docs-archive`、`docs-build`、`docs-merge`、`docs-revise`、`docs-tag` |
| SDX 交付 | 8 | `sdx-domains`、`sdx-solution`、`sdx-analysis`、`sdx-feature`、`sdx-prd`、`sdx-architect`、`sdx-design`、`sdx-test` |
| **合计** | **26** | |

> `agent-publish` 为规划新增：只负责本仓模块、技能与组合发行；不并入知识库发布（docs-publish）或第三方技能更新（skill-upgrade）。Decision、Validation 与 Bootstrap 通过公开能力复用，不另设独立技能。

## 分发入口分工

- `agent-install`：Agent 树安装、升级与修复；按包选择/预览/归属核对执行。
- `agent-publish`：仅发布本仓已验收模块、技能与组合（精确锁/制品 SHA-256/Tag/验收范围）。
- `skill-upgrade`：第三方技能追新（来源/链接/锁识别归属，补源与安装分别授权）。
- `docs-install`：知识库初始化与配置；`docs-upgrade`：知识库升级；`docs-publish`：知识库发布。三者分别编排对应的领域/分发公开能力，授权范围与失败处理按对象区分。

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
- 验收：清单与版本、依赖完整无环、公开资源可达、确定性编排回归与行为评测分离（未运行评测标 `NOT_RUN`）；跨技能交接走查 `docs-ontology`、`docs-link` 与六个分发技能；可点击链接仅指向现存文件（如 `routing.md`）。

## 现有入口（当前仓库可点击）

- 需求与问题跟踪：使用工程根 `.sdd/feature-<feature>/`（会话目录外只写路径模式，不引用具体文件）。
- [技能路由](routing.md)
- 领域与包导航见 [agent/modules/README.md](../modules/README.md) 与 [总体设计](../DESIGN.md)。
