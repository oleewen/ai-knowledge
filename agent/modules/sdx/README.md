# SDX 需求交付契约（10 包，目标态）

> **定位**：需求交付各阶段产物契约：`shared`、`domains`、`solution`、`analysis`、`feature`、`prd`、`architecture`、`design`、`testing`、`decision` 十个同级独立发布包。根目录仅导航不计数；各包 README 到文件级，逐项注释职责，按共同读写就近合并。
> **边界**：目标 11 个技能（9 个阶段入口、独立决策与跨阶段审查） 负责交互、授权与编排；本组包公开版本化契约、Python 接口和只读校验命令；消费产物无需安装生成方实现，实际调用其解析实现时声明运行依赖。旧格式只读识别并显式迁移；稳定编号不得重排或复用。现行契约：`shared/contracts/identity.md`、`architecture/contracts/central-spec.md`、`decision/contracts/adr.md`、`decision/contracts/lifecycle.md`。

## 十个独立包与产物归属

| 包 | 产出的契约/产物归属 | 直接依赖 | 阶段编排 Skill |
| --- | --- | --- | --- |
| `shared` | IDEA-ID 身份、产物注册与版本、路径布局、生命周期、追溯、交接、Profile 与适配 | 无运行依赖（纯契约） | 所有 SDX 技能 |
| `domains` | `DOMAIN-MAP.md` 总览价值链与领域、`DOMAIN-{BD-ID}.md` 六章；候选/正式实体绑定与关系检查 | `shared` | `sdx-domain-division` |
| `solution` | `SOLUTION-*.md` 七章、方案系列版本链、交付包与演进 | `shared` | `sdx-solution` |
| `analysis` | `ANALYSIS-*.md` 七章、目标/范围/里程碑与追溯 | `shared` | `sdx-analysis` |
| `feature` | `FEATURE-*.md` 六章、FR/BR/NFR、MVP 分配与硬依赖 | `shared` | `sdx-feature` |
| `prd` | 按 MVP 的 `PRD-*.md` 十一章、流程/UC/US/AC/NAC | `shared`、`feature`（消费） | `sdx-prd` |
| `architecture` | `ASD-*.md` 三章与 `FUNCTION-*.md` 六章（每份正式 ASD 至少一份 FUNCTION，单服务同样必选） | `shared`、`prd`（消费） | `sdx-architecture`（ASD）、`sdx-function-spec`（FUNCTION） |
| `design` | 每应用每 MVP 一份 `DSD-*.md` 三章，可绑定多份 FUNCTION | `shared`、`architecture`（消费） | `sdx-design` |
| `testing` | 每系统/应用每 MVP 一份 `TDD-*.md` 六章、用例/断言/追溯/回归 | `shared`、按需 `architecture`/`design` | `sdx-test` |
| `decision` | `ADR-*.md` 六章、`CONTEXT.md` 派生台账、状态与替代链 | `shared` | `sdx-decision`，各阶段也可按需调用公开契约 |

> 依赖方向：`domains/solution/analysis/feature/prd/architecture/design/testing/decision → shared`；`prd` 消费 `feature`；`architecture` 消费 `prd`；`design`/`testing` 消费 `architecture`（`design` 可绑定多份 FUNCTION，不作为 ASD 替代）；模块不得依赖 Skill、不得依赖 `dev/`。

## 文件级目标目录树

```text
agent/modules/sdx/
├── README.md                 # 本组导航、依赖矩阵、产物归属与交接图
├── shared/                   # [1/10] identity/artifacts/layout/lifecycle/traceability/handoff/profiles
├── domains/                  # [2/10] model/inputs/methods/artifacts/traceability/profiles
├── solution/                 # [3/10] model/inputs/methods/business-architecture/delivery/artifacts/evolution/traceability/handoff/profiles
├── analysis/                 # [4/10] model/inputs/methods/impact/risks/planning/artifacts/traceability/handoff/profiles
├── feature/                  # [5/10] inputs/capabilities/requirements/prioritization/dependencies/planning/risks/artifacts/traceability/handoff/profiles
├── prd/                      # [6/10] inputs/product/processes/interactions/use-cases/stories/rules/data/nonfunctional/acceptance/artifacts/traceability/handoff/profiles
├── architecture/             # [7/10] inputs/drivers/decomposition/views/specifications/decisions/rollout/artifacts(asd,function)/traceability/handoff/profiles
├── design/                   # [8/10] inputs/structure/interfaces/domain/data/consistency/quality/implementation/decisions/artifacts/dsd/traceability/handoff/profiles
├── testing/                  # [9/10] inputs/strategy/methods/cases/regression/data/environments/coverage/readiness/automation/artifacts/tdd/traceability/profiles
└── decision/                 # [10/10] model/assessment/resolution/lifecycle/artifacts(adr,context)/traceability/handoff/profiles/validation
```

## 跨阶段交接约定

目标入口 `sdx-review` 通过 Shared 与各阶段公开契约只读核对追溯、漂移与交接就绪，不代签审批或修改产物。

- `shared` 区分会话确认、产物审批（draft/review/approved/superseded/withdrawn）与基线有效性（valid/stale/unverified）；产物只维护直接引用 + 身份/版本/摘要；变化派生覆盖与反向影响；基线变化重审受影响范围，不自动改写状态。区分必需/条件/可选/等价输入。
- `analysis` 与 `feature` 同链；PRD 起含 FUNCTION 显式声明 `mvp_phase: MVP-{N}`（N 正整数）。
- **每份正式 ASD 必须至少一份 FUNCTION（单服务同样必选）**；`FUNCTION` 以 ASD 为父、ASD 以 PRD 为父；按 APP 分配，可按 MS 与规约标签拆分。FR 唯一提供方、消费者及外部契约边界由 Architecture 定义。
- `design` 按应用与 MVP 编写，可绑定多份 FUNCTION；缺 FUNCTION 仅可分析、禁止正式交付，ASD 不得替代 FUNCTION；多份规约按归属与摘要逐份核验。
- `testing` 区分设计覆盖、执行率、通过率与盲区，TDD 六章覆盖策略/用例/数据/环境/就绪/自动化；AC/NAC 关联有动作和断言的用例；设计就绪、执行就绪、退出与发布审批独立判定。
- `decision` 区分业务取舍、阶段设计决定与持久 ADR；新提议经明确批准生效，同主题冲突须裁决，实质变化通过无环替代保留历史；`CONTEXT.md` 由正文派生，重号/解析失败/扫描不全时禁止覆盖；干预性交接仅在依赖未决/冲突/失效/占位/无法核实决策时阻断。

## 版本与验收

- 包、公开契约、数据格式、模板、Profile 分别管理版本；稳定编号（IDEA-ID、FR/BR/NFR/UC/US/AC/NAC、ADR 编号）不重排或复用；旧格式只读识别与显式迁移。
- 独立验收：清单与版本、依赖完整无环、公开入口、契约/格式兼容、独立安装、包内回归与跨阶段集成（`agent/dev/integration/`）分别验证；必要跨包端到端覆盖 Analysis 到 TDD、单服务缺 FUNCTION 阻断与多规约消费。可点击链接仅指向现存契约文件。
