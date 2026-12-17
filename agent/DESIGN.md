# Agent 模块化架构设计

Agent 采用单仓模块化架构。领域契约及实现归 `modules/`，用户操作与工作流归 `skills/`，仓库研发设施归 `dev/`。模块与技能可独立发布、安装和升级。

本文供模块维护者、Skill 作者和发布人员使用。目录均相对 `agent/`，命令见 [技能清单](skills/README.md)。

- [设计依据](#设计依据)
- [整体架构](#整体架构)
- [目录结构](#目录结构)
- [模块职责](#模块职责)
- [依赖与交接](#依赖与交接)
- [文件与发布单元](#文件与发布单元)
- [架构验收](#架构验收)

## 设计依据

设计优先级依次为职责正交、模块独立、人类可读、AI 按需加载。按领域分组，统一发现模块。本体模型与引擎分别发布，实例操作可以只依赖轻量模型。包版本、模型版本、实例 Profile 和知识库发布记录各自管理。

本设计约束 Agent 能力组织。四层知识库的实体 ID、跨库引用、`requirements/REQUIREMENT-{IDEA-ID}/` 路径和业务产物语义保持稳定。

## 整体架构

`skills/` 编排用户命令，`modules/` 提供领域契约与实现，`dev/` 承载仓库研发设施。箭头从调用方指向提供方。

```mermaid
flowchart TD
    subgraph SKILLS["skills/ 用户命令与工作流"]
        SK["技能包"]
    end
    subgraph CORE["modules/core 通用基础与协作"]
        C["collaboration / writing"]
        R["foundation"]
    end
    subgraph KNOWLEDGE["modules/knowledge 知识模型与维护"]
        A["authoring"]
        I["indexing"]
        F["federation"]
        N["instance"]
        E["ontology/engine"]
        T["标准实体输入契约"]
        M["ontology/model"]
    end
    subgraph SDX["modules/sdx 需求交付契约"]
        S["sdx"]
    end
    subgraph PLATFORM["modules/platform 校验与分发"]
        V["validation"]
        D["distribution"]
    end
    subgraph DEV["dev/ 仓库研发设施"]
        DV["测试 · 评测 · 集成 · 迁移 · 工具"]
    end
    CV["各领域公开校验器"]
    SK --> C
    SK --> A
    SK --> I
    SK --> E
    SK --> S
    SK --> D
    A --> F
    A --> N
    F --> N
    N --> T
    E --> T
    T --> M
    E --> M
    N --> M
    S --> N
    I --> R
    N --> R
    D --> R
    V -. 发现 .-> CV
```

## 目录结构

```text
agent/                         # Agent 协作资源根目录
├── README.md                  # Agent 资源入口与阅读导航
├── DESIGN.md                  # Agent 架构与验收契约
├── modules/                   # 领域契约与实现
│   ├── README.md              # 模块发现与分组导航
│   ├── core/                  # 通用基础能力与协作规范
│   │   ├── foundation/        # 运行环境、路径、工作区与配置
│   │   ├── engineering/       # 架构、开发、测试与 Git 规范
│   │   ├── development/       # 模块清单、技能包与评测规范
│   │   ├── collaboration/     # 澄清、授权、推进与验收流程
│   │   └── writing/           # Markdown 体例与写作规范
│   ├── knowledge/             # 知识模型、实例、联邦与维护
│   │   ├── ontology/          # 知识模型与图谱引擎
│   │   │   ├── model/         # 实体类型、关系与约束
│   │   │   └── engine/        # 模型组合、图构建、推理与查询
│   │   ├── instance/          # 实例身份、OKF 与文档结构
│   │   ├── federation/        # 联邦拓扑、清单与跨库引用
│   │   ├── authoring/         # 来源核对、事实冲突与知识维护
│   │   └── indexing/          # 文档扫描、导航与增量索引
│   ├── sdx/                   # 需求交付各阶段的产物契约
│   │   ├── shared/            # IDEA-ID、阶段路径与跨阶段追溯
│   │   ├── domains/           # 业务领域总图与分域关系
│   │   ├── solution/          # 解决方案、跨系统承接与版本链
│   │   ├── analysis/          # 需求分析、范围与里程碑
│   │   ├── feature/           # 特性分解、FR 与 MVP 划分
│   │   ├── prd/               # PRD、需求细节与验收条件
│   │   ├── architecture/      # 概要设计、FUNCTION 与中央规约
│   │   ├── design/            # 应用级详设与中央规约消费
│   │   ├── testing/           # 测试设计、用例与追溯
│   │   └── decision/          # ADR、决策状态与 CONTEXT 台账
│   └── platform/              # 统一校验与包分发
│       ├── validation/        # 检查器发现、调度与报告
│       └── distribution/      # 依赖解析、安装、发布与升级
├── skills/                    # 用户命令与工作流编排
│   ├── README.md              # 技能清单与命令导航
│   ├── routing.md             # 任务到技能的路由规则
│   └── <skill-name>/          # 单个技能的入口、工作流与门禁
└── dev/                       # 仓库研发设施
    ├── testing/               # 测试运行器与断言
    ├── evaluation/            # 技能行为评测设施
    ├── integration/           # 跨包集成与安装场景验证
    ├── migrations/            # 仓库级一次性迁移工具
    └── tooling/               # 架构检查与仓库维护工具
```

分组目录负责导航。具有独立清单的目录才是发布单元。所有技能集中在 `skills/<skill-name>/`，保留命令名称与平台发现入口。

## 模块职责

### Core

| 模块 | 维护内容 | 边界 |
| --- | --- | --- |
| `foundation` | Bash 与 Python 环境、路径、日志、文件操作、通用解析、Git 基础操作、工作区发现、配置读写 | 统一读取 `.docsconfig`，业务字段的含义和合法操作由消费模块定义 |
| `engineering` | 架构原则、Java、Maven、DDD、设计、测试和 Git 协作规范 | 维护工程协作的审批归属，正式发布标记由分发模块维护 |
| `development` | 模块清单、技能包结构、SKILL.md、评测与判分规范及模板 | 可分发给其他工程，仓库专用运行器归 `dev/` |
| `collaboration` | 澄清、授权、推进、烤干、暂停、待办、会话材料隔离 | 维护通用过程，具体动作与风险由技能绑定 |
| `writing` | Markdown 分类、受众、精简、入口文档体例 | 知识实例字段及 SDX 章节由所属领域定义 |

例如，某个工作区配置无法解析时，修改 `foundation`。若要改变工作区可选的安装范围，修改 `distribution`。工作区和配置能力随 `foundation` 发布。

### Knowledge

| 模块 | 权威内容 | 对外能力 |
| --- | --- | --- |
| `ontology/model` | 实体类型、属性、允许关系、基数、约束、推理规则、扩展约定 | 以 v2 的 `schema.json` 为机器规则真源，发布结构校验 Schema、领域初始化模板及按需派生产物 |
| `ontology/engine` | 模型组合、图构建、推理执行、图存储、查询、语义校验 | 提供生成、验证、构建和查询入口，封装 RDF、SHACL、OWL 与 SQLite 依赖 |
| `instance` | 实例身份构造与解析、OKF、frontmatter、视角表达、序列化及文件落点 | 读写实例，检查文档结构与身份，消费模型定义 |
| `federation` | 联邦拓扑、清单、跨库引用、消费登记、槽位与链接改写 | 分离只读解析、变更计划、写入执行和结果检查 |
| `authoring` | 来源核对、事实冲突、overview、提取、提炼、归档、构建、合并、修订及标记 | 定义各阶段前置条件、产物与失败恢复 |
| `indexing` | 文档扫描、导航模板、增量锚点、受管区块 | 解析和更新知识地图，保护其他生产方拥有的区块 |

领域本体只做增量扩展。模型组合核对 ID、版本和 SHA-256。模型定义实例身份的唯一域、组成字段和五视角约束，`instance` 实现身份与视角表达并适配标准输入。`ontology/engine` 消费标准数据，两者共享模型的轻量契约。OKF 的统一阅读入口归 `instance`。

`authoring/src/production/` 负责提取、提炼、归档和构建，`authoring/src/maintenance/` 负责合并、修订和标记。生命周期由流程表达，实体不增加状态字段。

**以 API 为例**，模型定义 API 类型及允许关系，实例模块按 APP、MS 和局部 ID 解析具体对象，联邦模块解析跨仓引用。生产模块根据已核实材料构建实例，索引模块维护阅读导航。本体引擎按需建立查询图。仅读写 Markdown 实例的用户无需安装完整图谱引擎。

### SDX

`analysis/`、`feature/`、`prd/` 是位于 `solution/` 之后的同级目录。各阶段就近维护产物契约、正式模板、校验实现与测试。目录顺序用于阅读，实际前置条件由产物契约声明。

| 目录 | 拥有的决定或产物 | 编排入口 |
| --- | --- | --- |
| `shared/` | IDEA-ID、阶段身份、路径、生命周期、跨阶段追溯 | 所有 SDX 技能 |
| `domains/` | 业务领域总图、分域及其关系 | `sdx-domains` |
| `solution/` | SOLUTION、跨系统承接与版本链 | `sdx-solution` |
| `analysis/` | ANALYSIS、目标、范围与里程碑 | `sdx-analysis` |
| `feature/` | FEATURE、FR、特性分解及 MVP 划分 | `sdx-feature` |
| `prd/` | 所选 MVP 的 PRD、需求细节与验收条件 | `sdx-prd` |
| `architecture/` | ASD、FUNCTION、归属标签、中央规约生产与消费契约 | `sdx-architect` |
| `design/` | 应用级 DSD、中央规约的只读消费与实现细节 | `sdx-design` |
| `testing/` | TDD、测试策略、用例与追溯 | `sdx-test` |
| `decision/` | ADR、CONTEXT 台账、决策状态与触发条件 | 按阶段需要调用 |

中央规约由 `architecture/` 定义，由 `design/` 按公开契约只读消费。

### Platform 与研发设施

- `validation` 从已安装包清单发现领域检查器，按验收场景选择必需检查。统一入口默认检查当前知识根，`--scope` 指定目录范围。影响结论的依赖不可读时计为未完成，范围外缺口单独报告。退出码为 `0` 通过、`1` 失败、`2` 未完成，实际失败优先。报告列出场景、范围、必需检查、缺项及原因。
- `validate` 只读且只加载校验资源。`generate` 写入模型派生产物，`build` 写入 SQLite。
- `distribution` 负责包发现、依赖解析、安装映射、版本选择、发布与升级。领域内容的转换和兼容判断由相应模块提供。
- `dev/testing/` 提供测试运行器和断言，`dev/evaluation/` 提供行为评测基础设施，`dev/integration/` 验证跨包与安装场景。`dev/migrations/` 保存仓库级一次性迁移工具，`dev/tooling/` 保存维护工具。

## 依赖与交接

包清单声明完整的直接依赖，依赖检查以实际调用为准。

1. 技能依赖模块公开的契约、命令和函数。允许技能间按名称分流，禁止跨包导入私有脚本或把对方工作流作为共享规则定义。
2. 领域模块不回调 Skill。模块检查器返回结果给编排器，避免双向导入。运行代码不依赖研发目录。
3. 源码与安装环境通过统一的资源定位接口发现包。Markdown 使用相对当前文件的链接。安装器负责保持或重写链接，并验证安装后的可达性。
4. 通用正文区域解析归 `foundation`。增量时间和区块更新归 `indexing`。领域实现优先使用 Python，启动适配保留 Bash。

### 跨模块交接

| 场景 | 交接约定 |
| --- | --- |
| 归档到构建 | extract 与 distill 产出 overview 候选。archive 将已核实的知识写入所属视角章节。build 以已归档章节为主要输入，提炼实体并更新结构化事实。具体交接见下节 |
| 导航并行维护 | build 提供实体导航数据，indexing 提供区块更新接口。互相保留实体受管块与增量锚点，扫描完成不等于导航验收完成 |
| 统一验证 | 区分只读校验与显式生成。结构、关系、引用和事实核对分别报告，机器检查不能替代来源核对 |
| 跨阶段设计 | 分析可从原始材料开始。Feature 承接分析，PRD 绑定当前 MVP。后续阶段按实际可用的中央规约与设计输入声明覆盖范围 |

### 章节归档与实体构建

1. `archive` 核实来源，执行[事实冲突门禁](modules/knowledge/authoring/contracts/write-as-fact.md)，取得 `PASS` 和写入授权后，将知识正文写入所属视角章节。章节事实与现有实体冲突时，须明确裁决才可归档。涉及实体新增或变更时，先登记交接待办，记录拟写入的章节锚点和目标实体，再写章节。
2. 章节验收后，`archive` 结清对应 overview delta。overview 回写只更新流程状态。章节归档独立于实体构建验收。中断后由操作者核对章节状态并处理遗留待办，确认章节验收通过后再结清 delta。
3. `build` 以已归档章节为主要输入，可按用户明确选择的章节范围独立提炼新实体。变更已有实体时须核实依据、裁决冲突并取得授权。接续待办时核对章节锚点、相关实体和目标快照，独立完成冲突扫描并取得 `PASS` 后写入实体。构建失败时保留已验收章节与待办，复核章节与实体快照后接续失败环节。
4. 章节省略某条描述时保留对应实体事实。明确撤回须单独裁决，删除实体前须核实依赖并取得删除授权。待办记录章节与实体的待同步差异，实体及受影响引用核验通过后关闭。待同步期间，下游继续读取当前实体并标明受影响字段待同步。需要最新结构化事实的发布操作须等实体及引用验收通过。

## 文件与发布单元

### 模块文件

每个可分发模块必须提供 `manifest.yaml`，建议同时提供 `README.md`。分组导航目录可无清单。其余目录按需创建，纯规范模块无需提供实现目录。

| 路径 | 文件职责 |
| --- | --- |
| `README.md` | 模块定位、公开入口、阅读顺序 |
| `manifest.yaml` | 身份、版本、依赖、公开资源和分发范围 |
| `contracts/` | 语义、行为与决策边界 |
| `schemas/` | 可执行的结构化约束 |
| `templates/` | 领域正式模板 |
| `generated/` | 可重建的派生产物 |
| `src/`、`cli/` | 实现及命令适配 |
| `tests/` | 模块回归、夹具与断言 |

**规则维护**。每条规则确定一个维护位置。可枚举、可判定的规则优先结构化，语义与决策依据使用 Markdown。校验器直接解析正式模板时，由模板定义章节顺序。导航只指向定义。

**派生产物**。直接供离线消费者使用、且要求随版本审阅的产物可入库，并记录源版本、生成器版本和复现方式。其余在构建或运行时生成。TTL、SHACL、Profile Schema、能力清单逐项确定。SQLite 索引和单次评测结果不作为源定义发布。

### Skill 文件

| 路径 | 文件职责 |
| --- | --- |
| `SKILL.md`、`agents/openai.yaml` | 触发条件、边界、运行导航与平台发现 |
| `manifest.yaml` | 可分发 Skill 必备，声明版本、依赖和分发范围 |
| `references/README.md` | 场景化阅读导航 |
| `references/workflow.md`、`gates.md` | 技能执行顺序、授权差异、阻断和恢复 |
| `references/parameters.md`、`quality-checklist.md` | 专属参数与交付验收 |
| `references/anti-patterns.md`、`gotchas.md` | 选型纠偏与故障处置 |
| `assets/`、`scripts/` | 专属交互模板、示例与薄适配器 |
| `tests/`、`evals/` | 编排回归、行为样本、判分与失败分析 |

评测目录提供研发导航。研发入口链接到 grader、analyzer 和评测说明。运行包中的技能入口及其运行链接须完整可达。

### 技能与主要能力

本表说明职责归属，完整命令说明见技能清单。表中省略通用协作和基础依赖。

| 技能 | 主要消费模块 |
| --- | --- |
| `docs-agent`、`docs-simplify` | writing |
| `docs-extract`、`docs-archive`、`docs-merge`、`docs-revise`、`docs-tag` | authoring |
| `docs-distill` | authoring、federation |
| `docs-build` | authoring、instance、indexing |
| `docs-indexing` | indexing |
| `docs-ontology` | ontology/model、ontology/engine |
| `docs-link` | federation |
| `agent-install`、`agent-publish` | distribution，分别负责本仓 Agent 包安装与更新、发行 |
| `skill-upgrade`、`docs-publish` | distribution，分别用于第三方技能升级与知识库发布 |
| `docs-install`、`docs-upgrade` | distribution 及所选内容对应的领域模块 |
| 8 个 SDX 技能 | 见上文 SDX 对照表 |

### 版本与安装

架构包含 **40 个独立版本单元**。14 个模块包包括 core 5 个、knowledge 6 个、SDX 1 个、platform 2 个，另有 26 个技能包。SDX 各阶段共用一个发布版本。

模块与技能必须提供 `manifest.yaml`，通过 `kind` 区分。模块名使用领域限定路径，技能名使用命令名。发布号采用 `yyyy.MM.dd.N`，`N` 从 1 递增。依赖声明日期区间，`manifest.lock` 固定精确版本和摘要。同一环境内每包只激活一个版本。格式代际独立于包版本，使用 Schema `2.0.0` 和实例 Profile `ai-knowledge/v2`。

安装先读取清单，计算所选包的直接与传递依赖，检查版本冲突和循环，再预览实际写入范围。已选包缺少清单时在任何安装写入前报错。遇到不兼容版本时报告依赖链，保留原安装。安装计划固定各包的精确版本、制品来源、目标路径和运行包摘要，执行复用已预览的计划。清单摘要用于核对清单，运行包摘要用于核对实际制品。按锁安装遇到失配时在写入前失败。显式更新才重新求解并预览，并校验受影响的消费方。

同一 Agent 安装目标内，包文件、`manifest.lock`、安装归属记录与平台发现入口一起生效。安装或升级遇到可捕获的失败时须整批恢复，并核验入口及链接。断电或强制终止后，由操作者从备份恢复并复验。联邦跨仓写入保留可恢复记录。

源码树与安装树的 `modules/`、`skills/` 同构。`bootstrap` 引导最小运行资源，由 `distribution` 负责安装。安装支持位置、平台、工作区、组件选择和预览参数。支持 `minimal`、`engineering`、`knowledge`、`ontology`、`sdx`、`development`、`full` 及按需选择。Bootstrap 的 Agent 与知识库阶段分别验收。知识库初始化失败时保留成功的 Agent 安装，重试先核对已安装组合，再接续知识库阶段。

`agent-publish` 仅发布有变化的包，配套交付包级 Git Tag、运行制品和 SHA-256。`releases/` 记录已验证组合的精确锁、制品摘要和验收范围。指定组合时，`agent-install` 按锁复现。按需选择可重新求解，精确版本与摘要均匹配时才继承组合的验收记录。

## 架构验收

模块回归随实现维护，行为评测随技能维护，关键评测作为门禁，发行验收不得引入回归。集成测试覆盖源码树和隔离安装树。macOS 本地验证，Linux 和 Windows Git Bash 通过 CI 验证。回归报告单独记录未执行项。

| 验收面 | 通过条件 |
| --- | --- |
| 模块边界 | 模块不依赖 Skill，技能不跨包导入私有实现，生产代码不依赖 `dev/`。运行依赖无环。依赖约束由 `core/development` 定义，`dev/tooling` 执行检查 |
| 模型一致性 | 隔离安装中，各运行消费者均加载所选 v2 模型，核对加载路径、版本与摘要。覆盖治理、关系与身份加载、Profile、引擎和领域 Schema 初始化 |
| 独立安装 | 分别验证实例读写、图谱查询、单个 SDX 技能及组合安装。源码树和安装树均能定位公开资源 |
| 安装与发行 | 按锁复现已验证组合，失配在写入前失败。验证可捕获失败的整批恢复、备份人工恢复及 Bootstrap 知识库阶段失败后的接续 |
| 内容与导航 | 业务实体 ID、跨库引用、需求产物路径、导航受管块、增量锚点及评测用例 ID 均有效。验证安装入口、链接与锚点、测试注册和评测材料 |
| 写入边界 | `validate` 全程只读。显式生成和升级分别验证预览、失败报告和恢复 |
| 章节与实体 | 覆盖按章节独立构建、已裁决变更、未闭合冲突、归档中断、构建失败后接续及章节省略。验证章节先验收、overview 后结清、待同步字段读取、发布门禁及实体和引用核验后的待办关闭 |
