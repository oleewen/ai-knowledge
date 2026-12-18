# Agent 模块导航

> **定位**：按能力定位模块组、公开入口、职责范围与目标 README，并从本页进入总体设计、Packaging 目标态契约与依赖审计契约。本页是 A 类人类入口，保留唯一 `# H1`；内容描述最终目标架构；70 个目标包的 README 已作为设计文档落盘，运行实现/清单/锁/制品尚未迁移。

## 能力导航

目标共 **70 个模块包**：**Core 28**（Foundation 9、Engineering 5、Development 4、Collaboration 9、Writing 1）、**Knowledge 23**（Ontology 5、Instance 4、Federation 1、Authoring 10、Indexing 3）、**SDX 10**、**Platform 9**（Validation 3、Distribution 6）。导航目录、`agent/dev/`、发行组合和引导资源集合不另计发布单元。

> **阅读约定**：模块组 README 维护子包边界、依赖矩阵与协作关系；独立包 README 维护文件级结构、公开契约、使用方式与独立升级验收。目标包设计 README 已随本规格落盘；运行实现/清单/锁尚未落地，未落地路径只用代码字体/文本标注。现行可点击入口为 [Agent 资源入口](../README.md)、[Agent 模块化架构设计](../DESIGN.md)与[知识模块入口](knowledge/README.md)。

### Core（28 包）

| 模块组 | 能力入口 | 职责范围 | 目标 README（设计已落盘，运行实现未迁移） |
| --- | --- | --- | --- |
| Foundation（9） | 环境/进程；路径、文件摘要、备份、原子替换、文件锁；日志与输出流；Git 仓库操作；Markdown 语法/有效正文/章节边界；工作区发现与上下文；配置读写；公开资源定位；统一 CLI | 9 个叶子独立发布。`common/` 可脱离 Agent 使用，内部仅 `git → runtime`；`workspace`、`config`、`resources` 依赖 `filesystem`，`workspace` 另依赖 `config`；`cli` 按声明发现已安装命令并检查重名，不静态依赖全部提供方；通用基础不得反向依赖 Agent 基础，Foundation 不解析联邦清单或反向依赖 Federation | `agent/modules/core/foundation/README.md`；`common/{runtime,filesystem,logging,git,markdown}` 与 `agent/{workspace,config,resources,cli}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Engineering（5） | 通用架构、DDD/六边形、设计、编码、构建、测试与 Git 审批；Java 架构到包结构；Spring 框架用法；Dubbo Spring 集成；Maven 编译、打包、依赖规则 | `engineering/`、`stacks/` 只作导航，5 个叶子独立发布。`java`、`maven` 依赖 `common`；`spring`、`dubbo` 依赖 `java`；Dubbo 按需依赖 Spring；Maven 按需依赖 Java 或 Spring；直接使用 Common 时显式声明；不设 Engineering 统一 CLI，校验由 `platform/validation` 调度 | `agent/modules/core/engineering/README.md`；`common`、`stacks/languages/java`、`stacks/frameworks/spring`、`stacks/middleware/dubbo`、`stacks/build-tools/maven` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Development（4） | 清单、身份、版本、运行/研发依赖、能力、导出与派生产物契约；模块布局与边界；Skill 最小结构、布局、路由与编排；行为评测模型、断言、证据、判分与校准 | `packaging` 定义通用契约，类型专属规则就近维护；`modules`、`skills` 依赖 `packaging`；`evaluation` 独立于 Skills；运行与研发依赖分别核验；`dev/tooling` 执行源码审计并报告未覆盖项 | `agent/modules/core/development/README.md`；`packaging`、`modules`、`skills`、`evaluation` 各自独立包 README（未落地；Packaging 目标态说明见 `agent/modules/core/development/packaging/README.md`） |
| Collaboration（9） | 逐问/分轮批量提问；意图澄清；决策挑战与收敛；授权范围/复用/失效/撤回；流程状态/动作/Profile；完整单元推进；轻流程；待办生命周期；会话材料隔离与校验 | `clarification`、`grilling` 依赖 `questioning`；`workflow/cycle` 依赖 `model`、`authorization`、`clarification`、`grilling`；`workflow/light-flow` 依赖 `model`、`authorization`；纯协议模块无需 Foundation 运行时；`session/artifacts` 按需使用 `foundation/common/filesystem`；不解析知识交接字段，不替代 Handoff 的开放任务适配 | `agent/modules/core/collaboration/README.md`；`interaction/{questioning,clarification,grilling,authorization}`、`workflow/{model,cycle,light-flow}`、`session/{todo,artifacts}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Writing（1） | 文档 A/B/C 分类、受众、结构、语言、精简、一致性、入口文档体例、Profile 组合与质量校验 | 单包独立发布；`formats/markdown` 复用 Foundation Markdown 解析；按默认、领域、Skill、本次要求逐层组合，无工程配置层；风格配置不得覆盖事实、强制结构与验收约束；语义审查与机器校验分开；正式模板与分析规则归领域模块，不复制到 Skill | `agent/modules/core/writing/README.md`（未落地） |

### Knowledge（23 包）

| 模块组 | 能力入口 | 职责范围 | 目标 README（设计已落盘，运行实现未迁移） |
| --- | --- | --- | --- |
| Ontology（5） | 通用元本体、知识库元模型、领域扩展与标准实体/批次/图契约；模型组合、校验、图构建、推理、溯源；SQLite 图/全文存储；实体/遍历/检索/统计/溯源查询；标准批次 CLI | `engine` 只依赖 `model` 公开契约；`storage` 依赖 `model`；`query` 依赖 `model` 与 `storage` 只读接口，不依赖 Engine；`cli` 按命令编排公开能力，可脱离 Skill；标准批次消费 Federation 已解析引用、来源与未解析项，图构建器不得另行解析联邦清单；校验无需 Storage，查询无需 Engine | `agent/modules/knowledge/ontology/README.md`；`ontology/{model,engine,storage,query,cli}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Instance（4） | 限定身份构造/解析、宿主链消歧与核验；逻辑实体、OKF/Markdown、Profile 与局部无损读写；标准实体批次导出、交换契约与覆盖范围；身份/文档/批次 CLI | `identity`、`document` 依赖 `model` 公开契约；`exchange` 复用 `document` 逻辑字段；`cli` 通过三个核心包公开接口执行；实例核心可脱离 CLI 与 Ontology Engine、Storage、Query；Instance 不反向依赖 Federation，向 Federation 公开身份解析与文档定位/预览/单文件无损写入接口；按已核实宿主链消歧，不从路径推断归属 | `agent/modules/knowledge/instance/README.md`；`instance/{identity,document,exchange,cli}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Federation（1） | 联邦模型、Profile、清单、拓扑、解析、引用、槽位、操作、校验与 CLI；稳定库身份、层级、双边治理归属、单边消费登记、跨库写计划/锁/恢复 | 单包独立发布；默认离线；归属登记形成无环森林，消费单边登记不改归属、不建槽位、不参与上行蒸馏；允许合法消费环路并防重复遍历；消费 Instance 公开契约核实实际身份与定位；部分失败停写并保留恢复记录；校验器只读，禁止反向调用写入 | `agent/modules/knowledge/federation/README.md`（未落地） |
| Authoring（10） | 公共治理（来源/候选事实/冲突/核验）、三列 overview、最小变更计划与恢复交接；提取、蒸馏、归档、构建；合并、修订、检索标记 | `authoring/`、`production/`、`maintenance/` 只作导航，10 个叶子独立发布。事实变更须 PASS 与有效授权，CONFLICT/UNVERIFIED 阻断；变更先登记 Handoff 待办与计划；归档先写章节并验收，构建失败保留章节与开放交接并只重试构建；摘录持久决策须核验 Decision 有效结论；各阶段按公开产物交接，不向实体正文/元数据添加流程状态 | `agent/modules/knowledge/authoring/README.md`；`authoring/{governance,overview,handoff}`、`production/{extract,distill,archive,build}`、`maintenance/{merge,revise,tag}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Indexing（3） | 扫描范围/覆盖缺口/增量基线；导航贡献契约、模板渲染与完整验收；受管区块标记、归属、局部更新与原子替换 | `blocks` 仅依赖 Foundation Markdown/Filesystem，默认 Python API 调用；保护人工正文、围栏代码、锚点与换行，禁止区块交叉/嵌套/跨段；局部成功不推进未完成范围，Build 单独更新实体块不推进扫描基线；完整范围收尾复核后才推进扫描基线；局部导航更新不得代替全量验收 | `agent/modules/knowledge/indexing/README.md`；`indexing/{scanning,navigation,blocks}` 各自独立包 README（设计已落盘，运行实现未迁移） |

### SDX（10 包）

十个同级独立包，无嵌套模块组；`agent/modules/sdx/` 仅作导航。组说明目标为 `agent/modules/sdx/README.md`（未落地），逐项注释文件级目录树与交接见各独立包 README（未落地）。

| 包 | 能力入口 | 职责范围 | 目标 README（设计已落盘，运行实现未迁移） |
| --- | --- | --- | --- |
| `shared` | 身份、路径、追溯、交接 | IDEA-ID、阶段身份与路径、产物注册、生命周期、基线、追溯、交接与场景适配；产物只维护直接引用，由此派生覆盖与反向影响 | `agent/modules/sdx/shared/README.md` |
| `domains` | 候选领域、正式业务实体与分域关系 | 证据充分后才绑定正式业务实体；候选领域与正式实体分开管理，缺口单列 | `agent/modules/sdx/domains/README.md` |
| `solution` | 方案版本、跨系统承接 | 独立系列、完整方案版本、前版保留；区分草稿与生效版本；一个方案可承接多条 Analysis 需求链 | `agent/modules/sdx/solution/README.md` |
| `analysis` | 问题、目标、范围、里程碑 | 承接 Solution 方案与 Shared 身份；向 Feature 提供范围来源、候选功能与追溯依据 | `agent/modules/sdx/analysis/README.md` |
| `feature` | 特性分解、FR、MVP | 每个已承诺 FR 唯一分配到一个 MVP；说明规则、依赖、延期、排除与硬依赖；向 PRD 提供同一需求身份 | `agent/modules/sdx/feature/README.md` |
| `prd` | PRD、用例、用户故事、验收条件 | 继承 FR、BR、NFR；分别向 Architecture、Design、Testing 提供 MVP 验收投影；未承诺项不得混入正式交付范围 | `agent/modules/sdx/prd/README.md` |
| `architecture` | ASD、FUNCTION、中央规约 | **每份正式 ASD 至少包含一份 FUNCTION，单服务同样适用**；FUNCTION 明确唯一提供方、参与者、消费者及外部契约；ASD 不能替代 FUNCTION；中央规约由本包定义并对外公开 | `agent/modules/sdx/architecture/README.md` |
| `design` | DSD、多 FUNCTION 绑定 | 应用级 DSD、中央规约只读消费、实现细节；逐份核验 FUNCTION 身份、归属与摘要；缺少 FUNCTION 时仅可分析，不能交付正式 DSD；不得改写中央规约 | `agent/modules/sdx/design/README.md` |
| `testing` | TDD、策略、用例与追溯 | 区分设计覆盖率、执行率与通过率；缺失 DSD 时如实报告盲区；用例关联 PRD 验收条件并回溯 Architecture/Design | `agent/modules/sdx/testing/README.md` |
| `decision` | ADR、审批、替代、CONTEXT 台账 | ADR 正文为权威；CONTEXT 派生分类/编号/要点/状态/范围/来源/替代关系并显式预览重建；重号、解析失败或扫描不全禁止覆盖；替代关系不得成环；复用 Shared 分析影响并按需投影到 Ontology | `agent/modules/sdx/decision/README.md` |

- **SDX 交付链**：Domains → Solution → Analysis → Feature → PRD → Architecture（至少一份 FUNCTION）→ Design（可绑定多份 FUNCTION）与 Testing（TDD）；Decision 提供 ADR 权威与适用性查询，Shared 统一身份、路径与追溯；上游变更只重评受影响下游产物。

### Platform（9 包）

| 模块组 | 能力入口 | 职责范围 | 目标 README（设计已落盘，运行实现未迁移） |
| --- | --- | --- | --- |
| Validation（3） | 命令/参数/结果 Schema、检查器公开注册协议、场景/范围、退出码与报告契约；检查器发现、调度与缺失语义；报告汇总、失败优先、覆盖范围与离线比较 | 退出码固定为 `0` 通过、`1` 失败、`2` 未完成；失败与缺项并存返回 `1`，报告保留两者；缺必需项指出检查项与原因；不可读依赖计未完成，范围外缺口单列；`validate` 全程只读；Validation 发现领域检查器，不替代领域事实核验，不反向依赖领域写入 | `agent/modules/platform/validation/README.md`；`validation/{contracts,engine,reporting}` 各自独立包 README（设计已落盘，运行实现未迁移） |
| Distribution（6） | 来源、候选快照、精确制品、离线缓存与访问；根需求求解、约束图、精确锁、策略与差异解释；环境布局、文件归属、预览、事务、恢复与卸载；兼容评估、迁移路径、检查点、升级与回滚；变化发现、版本、可复现构建、制品、组合与 Tag；最小启动资源与分阶段引导 | 复用 Development Packaging 的身份/清单/能力/版本契约与 Foundation 环境/文件/摘要/Git/资源定位能力；运行与研发依赖分开求解，单环境每包仅激活一个版本；预览与执行共用精确计划，失配在写入前阻断；选择性升级优先保持无关版本；文件、入口、配置、锁与归属同受管事务恢复；卸载保留共享依赖；第三方技能外部失败停写、保留现场，不自动重试/换源/回滚；知识库先分批验收再推进版本；Bootstrap 先 Agent 后知识库，知识库失败保留成功 Agent，重试前核对身份与组合后只接续失败阶段 | `agent/modules/platform/distribution/README.md`；`distribution/{catalog,resolution,installation,upgrade,publishing,bootstrap}` 各自独立包 README（设计已落盘，运行实现未迁移）；平台全景 `agent/modules/platform/README.md` |

## 直接依赖矩阵

### 三类事实来源

| 事实来源 | 回答的问题 | 维护点与约束 |
| --- | --- | --- |
| **声明依赖** | 哪个包/技能在 `manifest.yaml` 的 `dependencies` 中声明了直接依赖、版本范围与用途 | 各包 `manifest.yaml` 是唯一维护点；包含运行依赖、研发依赖与启用能力依赖的声明；静态声明、启用能力闭包和安装组合**分别**检查运行依赖环；现行 ARCH 审计只读取依赖是否存在、是否成环及引用是否越界，不比较版本号 |
| **动态发现** | 运行时通过公开注册与发现协议按声明查找并调用哪些已安装能力 | 公开注册协议与能力声明是唯一维护点；不静态依赖全部提供方；缺少必需能力时明确报告，不隐式安装或替换 |
| **实际调用** | 正式运行代码真实调用了哪个公开导出或资源 | 只允许调用对方 `exports` 中的公开入口；实际调用必须声明直接依赖；遵循规范、说明链接或示例路径不等于运行时依赖；仅消费交付物不要求安装生成方，调用解析实现则转为运行依赖 |

> 下表方向均为“使用方 → 提供方”，是总体设计与 Packaging 目标态的组级/关键包直接关系；精确到包的直接依赖清单以各模块组 README、独立包 README 与 `manifest.yaml` 为唯一维护点。记号：`-->` 表示目标运行依赖（运行期应声明并实际调用）；`==>` 表示动态能力发现；`-. 消费交付物 .->` 表示仅消费公开交付物，不要求安装生成方。研发依赖与按启用能力生效的依赖不混入 `-->` 列，按上文三类事实来源分别声明和检查。

### 组级与关键包关系

| 使用方（目标） | 声明依赖 + 实际调用 `-->` | 动态发现 `==>` | 仅消费交付物 `-. ... .->` |
| --- | --- | --- | --- |
| Skills 分发组 | Core Foundation、Core Collaboration、Platform Distribution | Platform Distribution | — |
| Skills 写作组 | Core Writing、Core Foundation | — | — |
| Skills 知识联邦与检索导航组 | Knowledge Ontology、Knowledge Instance、Knowledge Federation、Knowledge Indexing、Core Writing | — | — |
| Skills 知识生产维护组 | Knowledge Authoring、Core Foundation、Core Collaboration | — | — |
| Skills SDX 组 | SDX、Knowledge Instance、Core Collaboration、Platform Validation | — | — |
| Knowledge Authoring | Knowledge Federation、Knowledge Instance、Knowledge Ontology、Core Collaboration、Core Foundation | — | SDX |
| Knowledge Federation | Knowledge Instance、Knowledge Ontology、Core Foundation | — | — |
| Knowledge Instance | Knowledge Ontology、Core Foundation | — | — |
| Knowledge Indexing | Core Foundation、Core Collaboration、Core Writing | — | Knowledge Instance |
| Knowledge Ontology | Core Foundation | — | — |
| SDX | Knowledge Ontology、Knowledge Instance、Knowledge Federation、Core Collaboration、Core Foundation | — | Knowledge Instance |
| Core Collaboration | Core Foundation | — | — |
| Core Writing | Core Foundation | — | — |
| Core Engineering | Core Writing、Core Collaboration | — | — |
| Core Development | Core Foundation、Core Collaboration、Core Writing | — | — |
| Platform Validation | Core Foundation | Knowledge Ontology、Knowledge Instance、SDX | — |
| Platform Distribution | Core Foundation、Core Collaboration、Knowledge Ontology | Core Foundation | — |

- **研发依赖（不属于上表三类运行关系）**：`agent/dev/`（Testing 等）研发依赖 Core Development、Platform Validation、Knowledge Instance、Knowledge Authoring、Platform Distribution，并消费 SDX 交付物；研发依赖不进入正式运行闭包，模块和技能正式文件不得引用 `dev/`（ARCH-03）。

包内关键边界：

- **Foundation**：`git --> runtime`；`workspace --> filesystem, config`；`config --> filesystem`；`resources --> filesystem`；`cli` 动态发现已安装命令，不静态依赖全部提供方。
- **Engineering**：`java --> common`；`maven --> common`；`spring --> java`；`dubbo --> java`，Dubbo 按需使用 Spring，Maven 按需使用 Java 或 Spring。
- **Development**：`modules --> packaging`；`skills --> packaging`；`evaluation` 独立于 Skills，不把评测框架变成 Skill 依赖。
- **Collaboration**：`clarification --> questioning`；`grilling --> questioning`；`workflow/cycle --> workflow/model, authorization, clarification, grilling`；`workflow/light-flow --> workflow/model, authorization`；`session/artifacts` 按需使用 `foundation/common/filesystem`。
- **Ontology / Instance / Federation / Indexing**：`engine --> model`；`storage --> model`；`query --> model, storage`（不依赖 Engine，校验无需 Storage）；`identity`、`document --> model`；`exchange --> document`；`cli --> identity, document, exchange`；`federation --> instance, ontology`；`indexing/blocks --> foundation/common/markdown, foundation/common/filesystem`；Instance 不反向依赖 Federation，Federation 消费 Instance 公开契约。
- **Validation / Distribution**：Validation 动态发现 Ontology、Instance、SDX 的公开检查器，不静态依赖全部提供方；Distribution 组内同时存在固定基础依赖与动态发现（`DIST ==> FOUND`），精确包级归属以 Distribution 各包 README 与清单为准；Packaging 只定义清单/身份/版本/能力/导出契约，求解、安装、升级分别归 Distribution 的对应包，遵循规范不等于运行依赖。
- **Packaging 示例（目标态）**：`docs-ontology` 实际调用 `knowledge/ontology/model` 公开加载契约和 `knowledge/ontology/engine` 公开构建/校验入口属于运行依赖，必须声明并安装提供方；启用联邦输入或图谱查询能力时，`knowledge/federation` 或相应 Ontology 能力包按启用与否进入能力闭包；读取已交付标准实体批次、`models.json` 及来源/覆盖清单属于仅消费交付物，不要求安装生成方；若实际调用解析实现，则自动转为运行依赖。

## 70 个目标模块包路径索引

以下路径均相对仓库根，是目标态定位索引，不代表目录或 README 已落地；导航目录、`dev/`、发行组合和引导资源不计入。

```text
Core / Foundation (9)
agent/modules/core/foundation/common/runtime
agent/modules/core/foundation/common/filesystem
agent/modules/core/foundation/common/logging
agent/modules/core/foundation/common/git
agent/modules/core/foundation/common/markdown
agent/modules/core/foundation/agent/workspace
agent/modules/core/foundation/agent/config
agent/modules/core/foundation/agent/resources
agent/modules/core/foundation/agent/cli

Core / Engineering (5)
agent/modules/core/engineering/common
agent/modules/core/engineering/stacks/languages/java
agent/modules/core/engineering/stacks/frameworks/spring
agent/modules/core/engineering/stacks/middleware/dubbo
agent/modules/core/engineering/stacks/build-tools/maven

Core / Development (4)
agent/modules/core/development/packaging
agent/modules/core/development/modules
agent/modules/core/development/skills
agent/modules/core/development/evaluation

Core / Collaboration (9)
agent/modules/core/collaboration/interaction/questioning
agent/modules/core/collaboration/interaction/clarification
agent/modules/core/collaboration/interaction/grilling
agent/modules/core/collaboration/interaction/authorization
agent/modules/core/collaboration/workflow/model
agent/modules/core/collaboration/workflow/cycle
agent/modules/core/collaboration/workflow/light-flow
agent/modules/core/collaboration/session/todo
agent/modules/core/collaboration/session/artifacts

Core / Writing (1)
agent/modules/core/writing

Knowledge / Ontology (5)
agent/modules/knowledge/ontology/model
agent/modules/knowledge/ontology/engine
agent/modules/knowledge/ontology/storage
agent/modules/knowledge/ontology/query
agent/modules/knowledge/ontology/cli

Knowledge / Instance (4)
agent/modules/knowledge/instance/identity
agent/modules/knowledge/instance/document
agent/modules/knowledge/instance/exchange
agent/modules/knowledge/instance/cli

Knowledge / Federation (1)
agent/modules/knowledge/federation

Knowledge / Authoring (10)
agent/modules/knowledge/authoring/authoring/governance
agent/modules/knowledge/authoring/authoring/overview
agent/modules/knowledge/authoring/authoring/handoff
agent/modules/knowledge/authoring/production/extract
agent/modules/knowledge/authoring/production/distill
agent/modules/knowledge/authoring/production/archive
agent/modules/knowledge/authoring/production/build
agent/modules/knowledge/authoring/maintenance/merge
agent/modules/knowledge/authoring/maintenance/revise
agent/modules/knowledge/authoring/maintenance/tag

Knowledge / Indexing (3)
agent/modules/knowledge/indexing/scanning
agent/modules/knowledge/indexing/navigation
agent/modules/knowledge/indexing/blocks

SDX (10)
agent/modules/sdx/shared
agent/modules/sdx/domains
agent/modules/sdx/solution
agent/modules/sdx/analysis
agent/modules/sdx/feature
agent/modules/sdx/prd
agent/modules/sdx/architecture
agent/modules/sdx/design
agent/modules/sdx/testing
agent/modules/sdx/decision

Platform / Validation (3)
agent/modules/platform/validation/contracts
agent/modules/platform/validation/engine
agent/modules/platform/validation/reporting

Platform / Distribution (6)
agent/modules/platform/distribution/catalog
agent/modules/platform/distribution/resolution
agent/modules/platform/distribution/installation
agent/modules/platform/distribution/upgrade
agent/modules/platform/distribution/publishing
agent/modules/platform/distribution/bootstrap
```

## 模块组 README 与独立包 README 的职责

| 文档层级 | 必须维护 | 不应承担 | 目标路径示例（未落地仅用文字/代码字体） |
| --- | --- | --- | --- |
| 模块组 README | 模块组边界、子包清单与职责、直接依赖矩阵、协作/交接关系、升级影响入口 | 不在组级复制独立包的文件级树和完整公开契约；不复制全局审计规则真源 | `agent/modules/core/foundation/README.md`、`agent/modules/knowledge/ontology/README.md`、`agent/modules/sdx/README.md`、`agent/modules/platform/distribution/README.md` |
| 独立包 README | **文件级目录树**（逐项注释职责）、公开契约/导出与资源、使用方式、输入输出、版本与兼容范围、独立升级验收、失败恢复边界 | 不复制其他包实现或规则真源；不把未落地路径写成可点击链接 | `agent/modules/core/development/packaging/README.md`（目标态设计说明）、`agent/modules/core/foundation/common/filesystem/README.md`、`agent/modules/knowledge/federation/README.md`、`agent/modules/platform/distribution/installation/README.md` |

文件级树的统一约定：

1. 未落地目录树必须逐项注释职责，并在树根或标题标明 `[目标/未落地]`；运行实现未落地的路径只作文字/代码说明，不伪造可点击链接；设计 README 本身可点击。
2. 已落地条目展示相对路径、公开导出或资源；跨包调用只能指向 `exports` 与公开资源，私有路径、`dev/` 与未导出文件不得成为跨包入口。
3. 每个独立包至少规划 `README.md`、`manifest.yaml` 与包内 `tests/`；`contracts/`、`profiles/`、`examples/`、`interfaces/`、`src/` 按职责与复杂度按需设置。
4. 独立升级验收至少覆盖：身份/版本唯一且可解析；直接依赖完整无环；公开边界成立；版本、公开契约与数据格式兼容可判定；最小隔离安装；独立运行与升级及消费者回归；制品可复现；失败可恢复。

## 反例走查一：跨组调用为何扩大安装范围

**场景**：`knowledge/indexing` 需要解析有效正文区域与章节边界，并刷新受管导航区块。它实际调用 `core/foundation/common/markdown`（以及需要本地文件摘要、原子替换时的 `core/foundation/common/filesystem`），这是从 Knowledge 组到 Core 组的跨组调用；同时按总体图，Indexing 还依赖 `core/collaboration` 与 `core/writing` 的公开约定/能力。

**走查路径**：`knowledge/indexing` → 声明并实际调用 `core/foundation/common/markdown`、`filesystem`（以及图中列出的 Core Collaboration/Writing 公开入口）→ 再由各提供方声明其直接依赖。`indexing/blocks` 的公开边界是 Foundation Markdown/Filesystem，不能直接触碰其私有实现或绕过导出。

**安装结论**：安装 `knowledge/indexing` 时，必须把运行代码实际调用的 Core 提供方及其传递运行依赖纳入运行闭包，并验证声明版本范围、公开契约、能力与数据格式兼容；缺失声明、私有调用、运行环或版本不兼容在写入前阻断。仅有说明链接、示例路径或“遵循规范”不产生运行依赖；不调用全部 Core 包，也不静态依赖全部提供方。

## 反例走查二：仅消费交付物为何不安装生成方

**场景**：Indexing 的导航更新读取 Instance 已交付的标准实体批次或导航贡献，以及其数据格式版本、来源与覆盖范围清单；它只按公开数据格式解析文件，不调用 Instance 的生成、解析或校验实现。

**走查路径**：`knowledge/indexing` 读取 `knowledge/instance` 交付物（总体图中的“仅消费交付物”箭头）→ 核对数据格式版本、完整性与覆盖范围，发现缺失或不可读时报告未完成/未覆盖，不伪造结论。Indexing 实际调用的仍只是自己的 Foundation 公开能力。

**安装结论**：仅安装 Indexing 自己声明并实际调用的运行依赖（如 `core/foundation/common/markdown`/`filesystem`）即可，不要求安装 `knowledge/instance` 或 Ontology/Federation 生成方。若 Indexing 改为调用 Instance 的解析/校验实现，则两者转为运行依赖，必须声明并在安装闭包中包含提供方；若只使用 Indexing 的只读校验器，则按该校验器的直接声明安装。安装范围的差异取决于**是否实际调用提供方实现**，而不是文件是否相关。

## 参考入口

- 总体架构、四类关系图例、70 包逐项树与发布单元计数：[Agent 模块化架构设计](../DESIGN.md)
- Packaging 目标态包契约：`agent/modules/core/development/packaging/README.md`（设计文档已落盘，运行实现未迁移）
- 现行静态依赖与引用审计规则： [依赖与架构图规则](core/development/contracts/dependencies.md)
- 现行知识模块公开契约入口：[知识模块](knowledge/README.md)
