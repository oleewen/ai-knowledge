# TODO-LIST53=2 

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [grilling.md § TODO-LIST](agent/modules/core/collaboration/contracts/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 旁路备忘（2026-12-10）

- [ ] **补齐 SPARQL v1 其余能力**：首版按 Q23=SP2 仅实现 BGP、SELECT/ASK/CONSTRUCT、GRAPH、ORDER/LIMIT；后续补齐 FILTER、OPTIONAL、UNION、MINUS、FROM/FROM NAMED、属性路径、聚合、OFFSET、BIND、DISTINCT、REDUCED、VALUES 与 ORDER EXPRESSION，并补能力矩阵测试。

### 旁路备忘（2026-12-16）

> **状态（2026-12-18）**：本段共 18 项主任务、155 项子任务，已由 8 份会话规格承接（总体架构与包契约、Core 模块、知识模型与联邦、知识运营与索引、Platform 运行时与发行、技能树、SDX 模块与交付链、研发基础设施），8 项设计验收已通过，代码迁移已分批规划，尚未执行。复合条目须逐项核对设计与运行证据后勾销，发布单元以 [Agent 总体设计](agent/DESIGN.md) 为准。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，统一 Agent 最终架构设计与验收口径**。先更新 [agent/DESIGN.md](agent/DESIGN.md)，再更新模块组和独立包 README，随后完善 Skills、dev 及发行设计。依赖、引用、统计及职责一致性验收通过后，另行制定源码迁移计划。以下模块待办共用此前提，本轮不执行迁移。
  - [ ] 总体设计仅写最终方案，先放模块依赖图，再放逐项注释职责的目录树。图中区分运行依赖、研发依赖、动态能力调用和交付物消费。`agent/modules/README.md` 提供能力导航，模块组 README 维护子包边界、依赖与协作矩阵，各包 README 写明文件级结构、公开契约、使用及独立升级条件。
  - [ ] 统一目标为 **104 个独立发布单元**，含 **70 个模块包、34 个技能包**。Core 28（Foundation 9、Engineering 5、Development 4、Collaboration 9、Writing 1），Knowledge 23（Ontology 5、Instance 4、Federation 1、Authoring 10、Indexing 3），SDX 10，Platform 9（Validation 3、Distribution 6）。导航目录、dev、发行组合和引导资源集合不另计。
  - [ ] 所有包仅消费公开契约及资源，实际调用必须声明直接依赖。静态声明、启用能力闭包及安装组合分别检查运行依赖环。模块不得反向依赖 Skill，正式运行不得依赖 dev。动态发现通过公开注册协议实现，消费交付物无需安装生成方，使用解析实现时仍声明依赖。
  - [ ] 独立模块必备 README.md、manifest.yaml 和包内验收测试。优先按能力组织，共同阅读修改的内容就近合并。interfaces/、contracts/、profiles/、examples/ 及能力内 src/ 按需设置。模块组、独立包和需要导航的复杂能力目录提供 README。
  - [ ] 分开声明运行资源、可选研发资源、构建输入及派生产物。正式引用在源码树与安装树均须可达。缓存和临时结果不发布，可重建产物按消费需求及复现要求决定是否交付。验收身份版本唯一、依赖完整无环、契约兼容、最小隔离安装、独立运行与升级、消费者兼容、包级及必要集成回归、制品复现和失败恢复。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Foundation 模块化设计文档**。本项仅涉及设计，不迁移源码。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步整体架构图、目录树、职责与依赖。
  - [ ] 在 `agent/modules/core/foundation/README.md` 写明带逐项职责注释的文件级目录树、边界表和依赖矩阵。`foundation/`、`common/`、`agent/` 仅作导航，9 个叶子模块独立发布、安装和升级。
  - [ ] 通用基础 `common/` 可脱离 Agent 使用，分为 `runtime`（环境与进程）、`filesystem`（路径、文件与备份）、`logging`（日志与输出流）、`git`（仓库操作）、`markdown`（语法结构解析）。内部仅 `git → runtime`。
  - [ ] Agent 基础 `agent/` 分为 `workspace`（工作区发现与上下文）、`config`（配置读写与公共结构校验）、`resources`（公开资源定位）和 `cli`（统一命令注册与分发）。前三者均依赖 `filesystem`，`workspace` 另依赖 `config`。消费方按需直接依赖两组模块，禁止通用基础反向依赖 Agent 基础或形成依赖环。
  - [ ] 在 `agent/modules/core/foundation/agent/cli/README.md` 设计独立 CLI 包。contracts/ 定义命令、参数和基础结果 Schema，registry/ 发现已安装命令并检查重名，routing/ 定位子命令，arguments/ 解析公共参数，execution/ 调用公开入口，help/ 查询可用能力，output/ 管理输出流，compatibility/ 适配历史别名，interfaces/ 提供入口，tests/ 验证注册及调用。按声明加载，缺少能力时明确报告。领域包保留专属命令、业务参数和退出码，CLI 不静态依赖全部提供方。
  - [ ] 为 Federation 提供工作区、文档根与本机运行目录定位。`filesystem` 提供文件快照、备份、原子替换和本机文件锁。快照记录修改时间（mtime）与内容摘要，支持锁内比对写前基线，发现外部变更时停止写入并报告冲突。写后返回新的修改时间与实读摘要。Foundation 不解析联邦清单，不反向依赖 Federation。`markdown` 为 Indexing 等消费方解析有效正文、章节与代码块边界。消费方负责变更计划、差异预览与业务验收。Agent 简单局部修改优先使用原生补丁，写前复核快照，写后核对实际差异。
  - [ ] 每个模块就近维护 `README.md`、`manifest.yaml` 和 `tests/`，`contracts/`、`src/` 等按职责与复杂度设置。Python 实现核心逻辑并通过标准导入调用公开接口，Bash 仅负责引导与调用公开 CLI，跨包资源文件通过 `resources` 定位。独立升级按独立清单、独立版本、独立回归测试和直接依赖声明验收。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Collaboration 模块化设计文档**。与 Foundation 设计并列推进，仅更新设计，不迁移源码。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步整体架构图、目录树、职责与依赖。
  - [ ] 在 `agent/modules/core/collaboration/README.md` 写明逐项注释的文件级目录树、职责边界表、依赖矩阵和升级验收条件。根目录与 3 个分组仅作导航，9 个叶子模块独立发布、安装和升级。按共同阅读和修改场景合并契约文件。
  - [ ] `interaction/` 下由 `questioning` 提供逐问和分轮批量提问策略，`clarification`（意图澄清）与 `grilling`（决策挑战与收敛）分别依赖它。`authorization` 独立定义授权范围、复用、失效与撤回。
  - [ ] `grilling` 定义决策记录与状态转换。每项记录稳定编号、主题、状态（待定、已确认、已替代、待复核）、结论、依赖项、被替代项和影响范围。修订时保留替代关系，沿依赖链识别影响，仅将受影响的结论标为待复核。每轮展示增量，续跑与交接时复用仍有效的结论。需要持久化时由调用方通过 `session/artifacts` 保存和读取记录。
  - [ ] `workflow/` 下由 `model` 定义状态、动作、转换和 Profile 的公共结构，不引入运行引擎。`cycle` 与 `light-flow` 均依赖 `model` 和 `authorization`，各自定义动作语义与状态转换。`cycle` 另依赖 `clarification` 和 `grilling`。暂停与恢复归所属流程，领域提供 Profile 和检查条件，Skill 绑定具体动作与风险。
  - [ ] `session/` 下由 `todo` 管理待办生命周期，Skill 将流程输出的未闭合事项交给 `todo`。`artifacts` 维护会话材料存放、引用隔离和公开校验器，按需使用 `foundation/common/filesystem`。纯协议模块无需 Foundation 运行时。由 Handoff 适配开放任务，Collaboration 管理待办生命周期与材料隔离，不解析知识交接字段。
  - [ ] 用 Markdown 维护行为语义、YAML 定义可枚举规则、JSON Schema 约束结构。逐模块验收独立清单与版本、回归测试、直接依赖声明、结构校验、状态转换引用、Profile 兼容性和跨模块引用可达性。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Writing 模块化设计文档**。与 Foundation、Collaboration 设计并列推进，仅更新设计，不迁移源码。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 更新总体架构与职责，在 `agent/modules/core/writing/README.md` 维护逐项注释的文件级目录树、职责边界、依赖关系、Profile 示例和升级验收条件。Writing 共用一份 `manifest.yaml` 和一个发布版本，按需加载公开资源。
  - [ ] 按能力就近维护契约、规则、校验实现与测试，合并常一起阅读和修改的文件。`common/` 下分别维护 `audience/`、`structure/`、`language/`、`simplification/` 和 `consistency/`，通用原则可跨格式复用。
  - [ ] `formats/` 统一管理文档分类、格式与体例。`formats/classification/` 定义通用 A/B/C 分类，`formats/markdown/` 复用 Foundation 的语法解析能力，维护格式映射与校验。`formats/entrypoints/` 维护 README、AGENTS 的体例与模板，明确两者与 INDEX 的分工。INDEX 正式模板与可嵌入 README 的导航片段归 Indexing Navigation，局部区块更新归 Blocks。
  - [ ] `profiles/` 集中维护契约、Schema、默认值、合并实现与测试。可配置项按默认、领域、Skill、用户本次要求逐层覆盖，无工程配置层。受众差异归领域或 Skill 的 Writing Profile，检查清单仅引用。风格配置不得覆盖事实、强制结构与验收约束。
  - [ ] `quality/` 集中维护检查结果契约、Schema 和校验组合，根目录 `cli/validate.py` 提供统一入口。区分语义审查与机器校验，具体检查就近维护，推进与授权归 Collaboration。
  - [ ] 验收独立版本与清单、直接依赖、模块回归、公开资源可达性、规则与 Schema 一致性、消费方 Profile 兼容性、模板与校验一致性及检查权限边界。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Ontology 模块化设计文档**。与 Foundation、Collaboration、Writing 并列推进，仅更新设计，不迁移源码。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 更新架构图、职责与依赖。Ontology 设 5 个独立发布包。
  - [ ] 在 `agent/modules/knowledge/ontology/README.md` 维护整体架构、交接契约、依赖矩阵与分级安装组合。由 `model/`、`engine/`、`storage/`、`query/`、`cli/` 各自的 README 维护逐项注释的文件级目录树、公开接口和验收条件。保留职责目录，合并共同阅读与修改的文件。
  - [ ] `model/meta-model/` 用 Markdown 和 JSON Schema 定义通用元本体。`model/definitions/knowledge-model/schema.json` 是知识库元本体的机器规则真源，分类目录维护语义与示例。领域本体仅增量扩展知识库元本体。按命名空间合并多个领域，核对 ID、版本和 SHA-256，拒绝覆盖与循环。记录未来支持多种本体语言与模型体系的演进方向。
  - [ ] 在 `model/contracts/` 按 `entity/`、`batch/`、`graph/`、`extension/` 纵向组织 Markdown、JSON Schema、轻量 Python 类型和一致性测试。支持内存批次与标准输入目录，后者包含 `manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl` 及可选的 `contents.jsonl`。包、各层本体及公共契约族分别管理版本。
  - [ ] `engine` 仅依赖 Model 的本体契约，按生成、图构建、校验、推理、溯源和流水线组织。固定输入与生效模型快照，校验扩展属性及关系，先做断言图 SHACL 校验，再执行 OWL-RL、记录不可约前提与来源、复核闭包。Model 按需发布可复现的派生产物并记录源摘要与生成器版本。
  - [ ] `storage` 依赖 Model，分离读写接口与 SQLite 后端，独立管理存储格式版本。支持 `graph` 和含正文全文索引的 `full` 构建，覆盖不足须报告。全量重建通过完整性检查后原子替换，失败保留旧库，预留增量接口。
  - [ ] `query` 依赖 Model 与 Storage 公开只读接口，按实体、遍历、检索、统计、溯源、SPARQL 和结果契约组织。Storage 提供 FTS 匹配与评分，Query 负责过滤与排序。禁止直接依赖私有表结构。
  - [ ] `cli` 独立发布，按能力组织命令，高频命令平铺，管理命令分组。实体输入仅接受标准批次，按命令检查可选依赖，编排 Engine 计算与 Storage 持久化。命令和 JSON 输出共用协议版本，与包版本分离。
  - [ ] 通过标准批次消费 Federation 已解析的引用、来源与未解析项。沿用“消费库 ID + 实体完整身份”的判重范围，验证多库消费同一权威实体，禁止图谱构建器另行解析联邦清单。
  - [ ] 验收轻量模型、模型管理、校验推理、构建、查询和完整安装。校验无需 Storage，查询无需 Engine，CLI 脱离 Skill 运行。用领域扩展样本贯通声明、取值、类型与基数校验、入图、存储、查询和溯源，覆盖非法输入及失败恢复。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Instance 模块化设计文档**。与 Ontology 设计并列推进，保留标准实体交接契约，仅更新设计，不迁移源码或实例数据。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 更新架构图、目录树、职责与依赖。Instance 设 4 个独立发布包。
  - [ ] 在 `agent/modules/knowledge/instance/README.md` 维护整体架构、依赖矩阵、安装组合和交接契约。由 `identity/`、`document/`、`exchange/`、`cli/` 各自的 README 维护逐项注释的文件级目录树、公开接口与验收条件。保留能力目录，合并共同阅读和修改的文件。
  - [ ] `identity` 依据 Ontology Model 的身份规则构造、解析和核验限定身份。文档 `id` 保存完整身份，文件名使用局部身份。按已核实的宿主链消歧，内存 Catalog 由消费方填充并报告查重覆盖范围。禁止从路径推断归属。各模块分别预览身份迁移影响，由 Skill 协调授权与执行。
  - [ ] `document` 分离逻辑实体、文档表达和原文快照。按 `model/`、`formats/markdown/`、`standards/okf/`、`profiles/`、`layout/`、`repository/`、`validation/` 组织，提供 OKF 统一分类与阅读入口。五视角表达归具体 Profile，四层存储布局单独配置。包、OKF、Profile、布局分别管理版本，保留已发布 v2 契约，按兼容性判定新增版本或代际。向 Archive、Build、Merge、Revise 提供知识章节表达、锚点定位、局部变更预览与无损读写接口，归档语义归 Authoring。
  - [ ] 在 Profile 中登记 `ontology.properties`，按生效模型适配命名空间限定的属性和关系。已有类型只追加可选属性，必填扩展使用子类型。用不可变快照和变更集预览差异，默认局部无损修改，新建或显式重写时完整序列化。预览和执行共用同一变更集。写前核对基线、结构与身份，通过 Foundation 原子替换单个文件。写后比对实读摘要与计划输出，复验实体身份、结构及局部修改范围。
  - [ ] `exchange` 复用 Document 的逻辑字段，声明式映射仅维护交换差异。单向导出标准实体，预留导入契约。内存批次与标准目录共用 Ontology Model 契约，保留显式类型、关系、正文区块、来源、模型摘要及覆盖范围。Skill 组合 Instance 与 Federation 的结果，Instance 禁止反向依赖 Federation。
  - [ ] 向 Federation 公开 `identity` 的限定身份解析与消歧接口，以及 `document` 的实体定位、变更预览与单文件无损写入接口。跨库链接改写由 Federation 规划。
  - [ ] `cli` 作为第四个包独立发布，集中提供身份解析、文档检查与预览、批次导出与核验入口。通过三个核心包的公开接口执行，核心包可脱离 CLI 独立使用。
  - [ ] 验收独立清单与版本、无环依赖、分级安装和公开校验器。覆盖同名消歧、身份与路径分离、读写往返、基线冲突、失败保护、扩展属性保真、批次一致性和版本兼容。实例操作无需安装 Ontology Engine、Storage、Query 或 CLI。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Federation 模块化设计文档**。与其余五项设计并列推进，仅更新设计，不迁移源码或联邦数据。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步架构图、职责与依赖，在 `agent/modules/knowledge/federation/README.md` 维护逐项注释的文件级目录树、依赖矩阵、交接契约与验收条件。Federation 作为 1 个包独立发布。
  - [ ] 平级组织 `model/`、`profiles/`、`manifest/`、`topology/`、`resolution/`、`references/`、`slots/`、`operations/`、`validation/`、`cli/`。按共同阅读和修改场景合并文件。分离逻辑对象、清单编解码与治理策略，AI Knowledge Profile 分区定义层级、归属、消费、引用与槽位规则。
  - [ ] 初始化时创建版本化 `knowledge-links.yaml`，用 JSON Schema 约束 `self`、`ownership`、`dependencies`、`sources`。以 `self.id`（`KB-<UUID>`）和 `self.layer` 为本库身份与层级真源。克隆、迁移、换父保留 ID，独立复制显式生成新 ID。目标登记分离 ID、定位与展示快照，实际身份不符时阻断。
  - [ ] 构建只读拓扑快照，记录基线、覆盖范围与未解析项。归属形成双边登记的无环森林，消费单边登记，允许合法环路并防重复遍历。按消费库 ID 与实体完整身份联合判重，允许多库消费同一实体，权威来源冲突须报告。消费登记不改变归属、不建槽位、不参与上行蒸馏。
  - [ ] 默认离线，依赖 Instance 公开契约核实目标身份与权威文件，向 Skill 交付解析结果、来源与未解析项。分离目标定位、引用策略和链接生成。按平台规则渲染分支、Tag 或 Commit 链接。槽位按归属派生，首期使用可读名称的符号链接，核对永久 ID，异常仅在显式授权后按计划修复。向 Distill 提供上行蒸馏的归属来源与覆盖缺口，向 Authoring 公开跨库引用影响分析，消费登记不参与上行蒸馏。向 Indexing 公开 `self.layer` 和获授权的跨库扫描范围，区分不可读目标与已排除目标。
  - [ ] 分离业务动作与公共执行机制。预览和执行共用不可变计划，按参与库文档根的规范路径排序加锁，锁内复核基线。跨仓写入前在本机运行目录保存计划、必要快照和执行进度。部分失败优先安全接续，允许显式回滚，保护后续编辑，复验通过后清理恢复材料。
  - [ ] 公开 Python API 和包内统一 CLI。包、清单、Profile、恢复记录格式和 CLI 协议分别管理版本。规则就近维护，联邦校验器只读汇总，禁止反向调用写入操作。隔离验收覆盖多仓一致性、离线解析、预览零写入、并发冲突、部分失败、接续、回滚与跨版本恢复。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Engineering 模块化设计文档**。仅更新设计，不迁移源码。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步架构图、目录树、职责与依赖。在 `agent/modules/core/engineering/README.md` 维护总览、边界与依赖矩阵，五个发布包分别在自己的 `README.md` 维护逐项注释的文件级目录树、公开入口和升级验收条件。
  - [ ] `engineering/`、`stacks/` 及技术分类目录仅作导航。`common/`、`stacks/languages/java/`、`stacks/frameworks/spring/`、`stacks/middleware/dubbo/`、`stacks/build-tools/maven/` 各有独立清单、版本、回归测试和升级路径。通用工程规范可脱离 Agent 使用，Agent 包开发规范归 Development。
  - [ ] `common/` 下由 `architecture/` 维护架构委员会负责的 MP/AP、DDD 建模、分层和六边形架构，知识原则 KP 归知识领域。`design/` 管组件、接口与数据设计，`coding/` 管命名、可读性、异常、日志与注释，`build/` 管依赖、制品与可复现构建，`testing/` 管测试策略和质量指标，`git/` 管审批、提交、分支和评审。SDX 维护阶段产物与追溯。
  - [ ] Java 和 Maven 依赖 Common，Spring 和 Dubbo 依赖 Java。Dubbo 按需依赖 Spring，Maven 按需依赖 Java 或 Spring，直接使用 Common 时显式声明。Java 维护架构到包结构的映射，Spring 维护框架用法，Dubbo 维护 Spring 集成，Maven 维护编译和打包插件。技术模板、检测工具与版本差异就近维护，按需使用 `versions/<tech-version>/`，技术版本与包版本分离。
  - [ ] `common/profiles/` 定义选用规则、阈值和冲突处理，按默认、技术栈、目标工程逐层组合，禁止配置绕过审批。按共同阅读和修改场景合并文件，按需维护 Markdown 语义、YAML 规则、JSON Schema 与只读校验器。由 `platform/validation` 调度公开校验器，不另设 Engineering 统一 CLI。
  - [ ] 拆分 `CONVENTIONS.md` 混合职责，跨域导航归 Agent 与模块总入口，分域核对旧链接与锚点。Git 操作归 Foundation，审批规则归 Engineering，授权有效性归 Collaboration，正式发布标题与标签归 Distribution。验收独立安装升级、直接依赖与可选组合无环、Profile 合并与审批约束、原则归属、模板和校验一致性及引用可达性。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Development 模块化设计文档**。仅更新设计，不迁移源码、技能或评测材料。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步架构图、目录树、职责与依赖。`agent/modules/core/development/README.md` 维护跨工程开发能力导航和依赖矩阵，`packaging/`、`modules/`、`skills/`、`evaluation/` 各自独立发布，在各包 README 维护逐项注释的文件级目录树、公开接口和升级验收条件。
  - [ ] Packaging 按 `manifest/`、`identity/`、`versioning/`、`dependencies/`、`capabilities/`、`exports/`、`distribution/`、`derived/` 组织公共契约。清单采用公共 Schema 加类型扩展。用 `kind + name` 标识包，加 `version` 标识发布版本。制品仓可存多版本，源码树和单个安装环境每包只激活一个版本。包、清单格式、公开契约分别管理版本，公开资源按稳定名称声明类型、位置与契约版本。
  - [ ] 按运行、开发区分依赖用途，分别支持必选与按能力启用。命令引用命名能力，能力声明直接依赖、兼容范围与检查要求。运行引用和研发引用分别核验依赖与可达性，说明链接仅查可达性，示例路径显式标识。遵循规范不引入运行依赖。Packaging 定义通用架构约束，类型专属规则就近维护，`dev/tooling/` 执行源码审计并报告未覆盖项。以 Authoring 为例校验治理、交接与知识库适配能力的条件依赖，区分只读契约消费与执行依赖。以 Indexing 校验导航贡献契约的公开声明和版本范围，分别声明扫描、渲染与区块更新能力的依赖。
  - [ ] Modules 与 Skills 依赖 Packaging，分别维护 `manifest/`、`layout/`、`testing/`、`scaffolding/`。统一文件职责，允许模块按能力组织。Modules 的 `architecture/` 约束模块边界和依赖方向，禁止模块反向依赖 Skill。`interfaces/` 定义 Python API、CLI、契约、Schema、模板与校验器的设计和兼容要求。
  - [ ] Skills 以最小必选结构和条件扩展管理布局，可发布 Skill 必含 `manifest.yaml`。`entrypoint/` 管 SKILL.md，`routing/` 管触发与分流，`references/` 管渐进披露，`orchestration/` 管编排与调用，`platforms/openai/` 管平台元数据。技能族自行维护扩展。脚本只做专属编排、参数转换与薄适配，禁止跨包调用私有实现或内嵌领域实现副本。
  - [ ] Evaluation 独立于 Skills，按 `cases/`、`assertions/`、`evidence/`、`grading/`、`analysis/`、`calibration/`、`reporting/`、`regression/` 维护公共模型、Schema 与模板。用例可组合路由、回答、交互、执行、产物、集成场景。逐断言声明证据，区分 `pass`、`fail`、`not-run`、`inconclusive`。关键断言必须通过，未执行和证据不足不得算通过。消费方按公共优先级和聚合规则声明验收策略。
  - [ ] Skills 按需消费 Evaluation。各 Skill 的 `agents/` 只放平台适配，`evals/` 放 README、`evals.json`、`grader.md` 及可选的 `analyzer.md`、`calibration/`，`tests/` 放编排回归、夹具与驱动。`dev/evaluation/` 负责仓库级运行和汇总。每个技能在 `evals/` 提供不含命令名的自然语言正例，存在相邻职责时补充边界反例。同步运行入口、研发导航和分发范围，避免运行链接指向未安装的研发材料。
  - [ ] 按共同阅读与修改场景合并文件。领域能力就近维护正式模板和具体检查，`scaffolding/` 按参数契约组合模板生成骨架，`validation/` 只组合检查并公开调用。提供 Python API，按需增加 CLI，实际调用 Writing、Foundation 时声明直接依赖。逐包验收独立回归、契约兼容、消费方兼容与隔离安装，覆盖清单约束、骨架生成、平台适配、判分校准及退化比较。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Authoring 模块化设计文档**。仅更新设计，不迁移源码、技能或知识数据。
  - [ ] 摘录持久技术决策时由 Authoring 调用 Decision 查询有效结论并复核一致性。业务知识正文仅摘录已确认要点，不直接链接 ADR，未核实内容不得作为事实写入。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步架构图、目录树、职责与依赖。`agent/modules/knowledge/authoring/README.md` 维护整体架构、依赖矩阵与交接顺序。`authoring/`、`production/`、`maintenance/` 仅作导航。三个公共包、四个生产包、三个维护包分别维护 README、独立清单、公开校验入口和回归测试。
  - [ ] 各包 README 给出逐项注释的文件级目录树、接口与升级验收条件。按职责就近维护契约、Schema、实现和具体检查，合并共同阅读和修改的文件。公开 Python API，按需提供 CLI。Skill 负责语义判断、交互授权和编排，各阶段按公开产物交接，不串联调用下一阶段。三个公共包的核心互相独立，各包自行维护 Profile 并按身份和版本组合。
  - [ ] `governance/` 按 `sources/`、`facts/`、`conflicts/`、`verification/`、`profiles/` 组织。候选事实表达主体、谓词、值、范围、来源与操作。知识库 Profile 定义事实优先级及核验范围。结合确定性检测和语义核验处理 HARD、SEMANTIC、POSSIBLE 冲突。事实变更须有 PASS 和有效写入授权，CONFLICT、UNVERIFIED 阻断，非事实修正须以差异证明 NOT_APPLICABLE。来源变化触发复核，裁决后重扫。
  - [ ] `overview/` 按 `model/`、`delta/`、`lifecycle/`、`formats/markdown/`、`profiles/`、`templates/`、`repository/` 组织。分离逻辑模型与三列表格，按独立知识要点比较、去重、归档及结清。维护章节映射和关键词附录表达。第三列仅存待归档的 [A]、[U]、[D]，未提及不能推断删除。读取可独立使用，写入事实时核验调用方提供的治理结果或调用 Governance。
  - [ ] `handoff/` 按 `model/`、`contracts/`、`checkpoints/`、`snapshots/`、`recovery/`、`adapters/todo/` 组织。统一最小变更计划的身份、格式版本、范围、基线、领域变更、前置条件、验收和恢复策略。预览与执行共用不可变计划，写前复核基线、授权与治理结果。单阶段只用契约时无需加载待办和恢复适配器。
  - [ ] 每个可独立验收的知识变更单元复用一条开放待办，按阶段记录检查点、必要来源定位与快照，复杂恢复材料按需隔离。来源核验细节留在过程材料，不建永久证据库或独立 EVID 文件，不向实体正文或元数据添加流程状态。接续前核对快照和已验收产物，保护后续编辑，避免重复写入。
  - [ ] `production/extract/` 按接入、分段、筛选、提取、映射、计划组织。文件、目录及内联文本共用来源适配契约。显式选择关键词、语义或混合策略，按命中批次更新，保留无关候选。通过 Overview 消费词表，不依赖 Tag 实现。
  - [ ] `production/distill/` 按选择、采集、抽象、聚合、映射、计划和分层 Profile 组织。经 Federation 只读取归属范围，沿应用到系统、系统到解决方案、解决方案到公司逐级蒸馏。全量比较仅替换归属明确的本范围候选，保护其他来源。覆盖不全时报告缺口，仅允许写入不受影响的已核实独立变更。
  - [ ] `production/archive/` 按选择、映射、核对、章节组织、影响、计划、执行、结清和交接组织。涉及实体变更时，Archive 与 Build 共享 Handoff 已核验变更计划，分别复核基线、治理结论和授权，不互设完成前提。实体正文保留结构化事实权威，计划不充当事实库。先登记交接，再经 Instance Document 按锚点局部写入章节。章节验收后结清对应要点，回写失败只重试结清。首次新增实体无需预先存在，构建失败保留已验收章节及开放交接。
  - [ ] `production/build/` 按选择、提炼、映射、核对、影响、计划、执行、导航与交接组织。支持消费有效变更计划、从已归档章节独立构建及定向维护已有实体。直接修订先形成受控计划，重新核验事实与授权。依生效 Ontology Model 识别扩展属性与关系，交 Instance 应用新增、更新、保留或明确撤回的变更集。删除前核实依赖并取得专项授权。章节、实体及受影响引用等必要产物全部验收后关闭交接。声明并维护实体导航区块，向 Navigation 提供已归档实体的完整身份、标题、视角、路径与覆盖范围，核对预期全集后通过 Blocks 更新，不推进扫描基线。按需接入 Federation 和 Ontology Engine，未执行检查不得计为通过。
  - [ ] `maintenance/merge/` 按输入、分块、落位、比较、决议、计划、转换和执行组织。结合结构、语义与显式落位，逐项记录决议，复核基线后一次写入采纳项。保护未采纳内容与源文件。知识正文接入事实治理，结构化实体经 Instance 变更接口处理。
  - [ ] `maintenance/revise/` 按意图、分类、关联发现、影响、计划、转换和执行组织。编辑、语义和结构修订可组合，分离检索与写入授权。主文件、关联文件和回链修复分批验收。身份、跨库引用和导航变更调用所属模块或交接，未闭合的一致性问题阻止整体验收通过。
  - [ ] `maintenance/tag/` 按词表、发现、匹配、标记、摘录、计划和执行组织。支持词频、规则与可选语义推荐，由用户选词。通过 Overview 局部更新附录、章节标记和架构摘录，分别验收并保护第三列。标记仅用于检索，不作为事实依据。
  - [ ] 逐包验证隔离安装、直接依赖、无环升级、并发保护和失败接续。维护模块的通用处理独立可用，知识库目标缺少必需治理能力时阻断。包、数据契约、Profile 与恢复记录分别管理版本，兼容时接续，不兼容时显式转换或阻断。同步来源证据口径、Archive 与 Build 交接顺序及 Overview 中四个技能的导航链接。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Indexing 模块化设计文档**。仅更新设计，不迁移源码、模板或存量导航文档。
  - [ ] 在 [agent/DESIGN.md](agent/DESIGN.md) 同步架构图、目录树、职责与依赖。`agent/modules/knowledge/indexing/README.md` 维护能力导航、依赖矩阵与交接契约。三个发布包各自维护独立清单、公开 Python API、只读校验器、回归测试及 README，逐项注释文件级目录树，按共同阅读和修改场景合并文件。
  - [ ] `scanning/` 按 `model/`、`discovery/`、`filtering/`、`metadata/`、`changes/`、`coverage/`、`profiles/` 组织，提供只读扫描 CLI。区分仓库根、多个扫描根和输出位置。合并默认、Profile 与显式规则，默认不跟随软链，显式启用时限定范围并防环。首期适配 Markdown。按拓扑、结构、精读三级分别报告发现、读取、分析、排除与缺口，语义分析证据由调用方提供。
  - [ ] Scanning 依赖 Foundation Filesystem，按需调用 Git、Markdown 和 Federation。合并基线后的提交、暂存、未暂存及未跟踪变化，保留新旧路径、类型变化及未决项，追查关联影响。管理路径、类型、内容摘要快照及本机可重建缓存，支持非 Git 工程。缺失可信基线时提供全量、补充基线或中止选项。收尾复核并补扫期间变化，持续变化时保留原基线。
  - [ ] `navigation/` 按 `model/`、`providers/`、`organization/`、`templates/`、`profiles/`、`rendering/`、`incremental/` 组织，提供生成与检查 CLI。分离文档、章节、条目、链接与片段模型。用稳定身份归并扫描数据、已核实语义与领域贡献。纯渲染可独立运行，按需消费 Scanning、Blocks、Federation 与 Foundation Markdown，不反向依赖领域生产方。
  - [ ] 模板定义结构，Profile 决定范围、分组、排序与引用边界。维护通用仓库、文档目录、元库根与四层知识库模板及可嵌入片段。业务层指南按本层知识引用规则生成链接，元库根显式选用 Profile。新文档生成完整骨架，存量文档只局部更新已声明区域。Build 提供视角入口和已归档实体全集，Navigation 按 Profile 渲染并对照预期集合核对缺失、多余、重复、路径及视角。
  - [ ] 每个输出独立验收。保留文内 `sdx-indexing:indexing_finished_ms`，与版本化 `indexing:baseline:v1` 元数据一起更新，记录范围与策略摘要、适用的 Git 版本和快照摘要。详细快照只存本机。旧时间锚点、缓存缺失或范围变化时复核兼容性，无法证明覆盖则补充基线或在授权范围内重扫。正文、覆盖、链接、受管区块及并发复核通过后才推进基线。局部成功不推进未完成范围，Build 单独更新实体块不推进扫描基线。
  - [ ] `blocks/` 按 `model/`、`markers/`、`ownership/`、`resolution/`、`planning/`、`execution/`、`validation/` 组织。仅依赖 Foundation Markdown 和 Filesystem，默认通过 Python API 调用。生产方声明命名空间、稳定区块名、容器、允许操作和兼容标记。支持成对区块与单点锚点，同名多实例须有显式标识。解析有效正文，独立核验标记和章节边界，禁止交叉、嵌套和跨段。
  - [ ] 在区块声明或相邻受管元数据保存规范化内容摘要，排除摘要自身。人工修改或归属不明时预览并裁决。旧标记兼容读，迁移、初始化和修复显式执行。异常标记阻断常规写入。分离内存变换和文件写入，同一快照组合多区块计划，预览组合差异，逐块核权后一次原子替换。写后核对实读摘要与计划输出，复验区块边界和块外字节。并发变更时重新定位并复核差异与授权，目标冲突则停止，保持块外字节、其他锚点、代码示例及换行方式。
  - [ ] 分别管理包、扫描结果、导航贡献、模板、Profile、基线及区块契约兼容性。隔离验收仅扫描、仅渲染、仅区块更新与完整导航，覆盖 Git 与非 Git、缓存丢失、历史格式、部分失败和幂等性。回归验证实体块不得越过 `### 3.3` 吞掉人工正文，无标记导航段初始化不得丢失完成锚点。验证 Build 与 Indexing 交替更新时相互保留内容，统一实体导航规范与全集验收口径。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Distribution 模块化设计文档**。仅更新设计，不迁移脚本、制品、安装环境或知识库。
  - [ ] 在 `agent/DESIGN.md` 同步架构图、目录树、依赖。更新 `agent/modules/platform/README.md` 平台全景，`agent/modules/platform/distribution/README.md` 仅维护导航、生命周期、职责与依赖矩阵。六个子包独立发布，各 README 给出逐项注释的文件级目录树、输入输出、公开接口、兼容范围、失败处置与验收。
  - [ ] 复用 Development Packaging 的包身份、清单、能力和版本契约及 Foundation 的环境、文件、摘要、Git 和资源定位能力。各包维护自己的公开模型，按引用组合计划，统一基线、计划摘要及授权语义。预览与执行共用精确计划，类别仅作需求输入。必需能力缺失或基线失配在写入前阻断，变化部分重新预览授权。基础自检独立可用，按需接入 Validation。
  - [ ] `catalog/` 按 model、sources、providers/{local,git,release,archive,external}、discovery、index、artifacts、trust、cache、access、interfaces、tests 组织。提供来源、包、能力、候选、快照、精确获取、核验、离线可用性与缓存接口。先取元数据再按需取制品，候选按 kind、name、version 定位，区分源码、正式发行及第三方来源。运行、研发、平台制品分别描述。相同制品内容一致才合并镜像，同版本冲突阻断。分支及 Tag 固定到提交，分别核验清单、制品、源码和目录快照摘要。
  - [ ] Catalog 默认显式本地来源与内存缓存，支持 local、offline、prefer-cache、refresh。持久缓存显式启用，元数据按时效刷新，制品按摘要寻址，临时写入后互斥核验并原子发布。清理先预览并保护在用和恢复资源。按来源、包范围、用途和操作核对授权、身份及可信发布依据，正式制品要求可信摘要，签名按策略验证。凭证只引用。备用来源须获准且内容一致，记录原始与实际来源。仅有限重试暂时性异常，隔离损坏内容，报告候选覆盖缺口。离线禁止隐式联网。
  - [ ] `resolution/` 按 model、selection、constraints、graph、solver、strategies、conflicts、locking、profiles、interfaces、tests 组织。核心只消费候选快照，按需调用 Catalog。预设 minimal、engineering、knowledge、ontology、sdx、development、full，允许自定义包及能力。统一求解多根需求，合并能力直至稳定，运行及研发闭包分开，研发资源与所属包同版本。检查版本区间、实际契约、平台、制品、固定及排除约束。确定性传播、回溯、循环检测与拓扑排序，派生消费者和影响范围。
  - [ ] 每个环境一份独立格式版本的 `manifest.lock`，记录根需求、环境条件、策略、快照、精确版本、能力、来源、依赖、契约和制品摘要。稳定指纹排除机器路径、时间及指纹自身。fresh 优先最新兼容正式版，frozen 失配即停，incremental 保持既有版本，selective 从目标起最小解锁，complete 全量重评。额外变更先确认，降级须显式允许，孤立依赖单列。公开求解、图、影响、锁生成与复核、差异和冲突解释，区分无解、来源不足和求解未完成。
  - [ ] `installation/` 按 model、environments、layout、platforms、mapping、ownership、planning、materialization、activation、transactions、recovery、removal、verification、interfaces、tests 组织。用户、项目和自定义环境独立标识、绑定工作区，禁止隐式跨环境补依赖。modules、skills 与源码同构，单份生效资源供多平台使用，平台适配器优先建立受管真实软链。仅按声明转换引用及权限，核验原始与落位摘要。环境级 `.agent-install/` 分存身份、精确锁、状态、归属、事务、备份和暂存。
  - [ ] Installation 按包和文件记录归属，明确共享且内容一致才允许多方声明。保护未受管、手改和历史归属不明资源，接管或覆盖须确认。仅执行已授权的文件级计划，零写入预览、环境互斥、共享目标冲突检查、复核、隔离暂存、备份与日志、激活、验收、提交状态。可捕获失败逆序恢复文件、入口、配置、锁和归属并复验。强制中断保留现场，由操作者核对后恢复，恢复失败阻断冲突写入。自身升级使用隔离执行环境。修复、卸载和清理共用事务，保留共享依赖及用户文件，重复操作幂等。
  - [ ] `upgrade/` 按 model、assessment、comparison、compatibility、impact、paths、migrations、planning、execution、recovery、profiles/{agent,knowledge,external-skills}、interfaces、tests 组织。对比版本、声明、能力、契约、制品和资源，复用 Resolution 分析消费者。分开判断风险与直接兼容、需要迁移、不兼容、待核实。优先直达，按领域声明选择分步路径。领域提供迁移与兼容判断，Upgrade 协调阶段并引用 Installation 事务。区分升级、降级与回滚。不可逆迁移须有备份、可验证恢复方案及专项授权。
  - [ ] Agent 升级保持无关版本，已选研发资源同步升级。知识库按 main 发布快照独立选版，全量对齐或基于可信版本增量升级，同版仅全量。根文件、顶层目录分批、领域迁移及全局收尾分别验收，保护正文和联邦身份，纯结构变更须有差异证明，事实与关系变化交领域裁决。全部必要条件通过后才推进版本。第三方 Skill 按来源、链接、锁识别归属，补源与安装分别授权。旧上游、本地、新上游三方比较，合并仅作候选。委托工具不得扩大范围，失败停写，不自动重试、换源或回滚。核对输出、实际内容与锁，留存恢复材料及逐项状态。
  - [ ] `publishing/` 按 model、discovery、changes、versioning、building、integrity、bundles、validation、planning、destinations、execution、profiles/{agent,knowledge}、interfaces、tests 组织。按有效制品、声明及契约识别变化包，消费者只因自身变化重新发行。每包独立分配 yyyy.MM.dd.N，正式构建固定已提交源码，开发构建另标。按清单可复现构建，自身制品不嵌套依赖。研发资源单独变化需发行时也递增所属包版本。核验 SHA-256、来源和策略要求的签名。正式版本不可覆盖，废弃、撤回、替代另记。
  - [ ] 在 `releases/` 以 packages/{modules,skills}/<name>/<version>、bundles/<profile>/<bundle-version>、indexes 分开组织记录，Git 保存元数据和验收依据，制品独立交付。Tag 分 modules、skills、bundles 命名空间，版本段用 v 前缀。Profile 表达需求，Bundle 独立版本锁定精确制品及验收范围，可导出完整离线集合。复用证据须匹配版本、摘要、能力和环境。必要回归、行为评测、消费者兼容、隔离安装和组合验收缺失时阻断。
  - [ ] 知识库四层统一 yyyy.MM.dd，发布点由版本与提交共同定位，保留同日重发条件、文件白名单、分支流程及 `docs-publish: version yyyy.MM.dd` 标记。列出同日全部发布点，日期有歧义时推荐最新，经确认锁定完整提交 SHA 并核验 main 可达性。消费端记录来源库身份、版本与完整 SHA，历史日期无法唯一定位时禁止增量。消费端兼容和升级单独判断。提交、推送和远端动作须明确授权，计划指纹仅核对一致性。发生部分失败立即停止，保留各目标、引用、制品及检查点，明确授权后恢复或接续。可重建派生产物失败单列告警。
  - [ ] `bootstrap/` 按 model、launcher、environment、acquisition、runtime、configuration、planning、stages/{agent,knowledge,completion}、orchestration、recovery、interfaces、tests 组织。launcher 生成可独立分发的根 `bootstrap.sh` 并验证一致性。Bash 5+ 仅检查启动前提、获取并核验引导资源，Python 负责正式编排。Publishing 构建预锁定最小运行集合，无额外包身份，启动时无需预装求解器。支持本地脚本、管道、本地元库、离线包及获准远程来源。分开检查发现、求解、获取和完整离线安装，禁止隐式修改全局环境。
  - [ ] Bootstrap 支持 agent、docs、both。命令参数、指定配置、环境变量、默认值依次解析，旧参数薄适配，冲突须澄清。整体预览零持久化写入，阶段分别验收，既有环境按需增量、修复、升级或恢复。Agent 交 Installation，失败阻断后续阶段。知识库由领域模块初始化，Federation 创建或核实 self.id、self.layer 并登记 sources.meta，保护正文与既有身份。知识库失败保留成功安装，复核基线后仅接续未完成阶段。保护用户元库、长期来源和恢复材料。
  - [ ] 统一 agent 命令命名空间，按公开导出注册 catalog、resolve、install、remove、repair、upgrade、publish、bootstrap、validate，由 Foundation Agent CLI 提供统一入口，Distribution 不另发 CLI 包。九个分发 Skill（Agent 五项、知识库安装、升级、重置和发布四项） 按意图编排，模块不回调 Skill 私有脚本。跨包验收归 `agent/dev/integration/`，覆盖空环境自举、按锁复现、单包升级、离线零联网、HOME 隔离、多平台入口、写入失败回滚后重试、共享资源卸载、同目标仅重试知识库、部分发布失败与显式接续。
- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Validation 模块化设计文档**。仅更新设计，不迁移源码、脚本或历史结果。
  - [ ] 在 `agent/DESIGN.md` 更新架构与依赖。`agent/modules/platform/validation/README.md` 仅维护导航、架构、依赖与接入说明。contracts、engine、reporting 独立发布，各包 README 逐项注释文件级目录，说明公开接口、版本范围和验收。
  - [ ] `contracts/` 按 registration、identity、request、result、coverage、invocation、compatibility、examples、tests 组织。以 YAML 编写 JSON Schema，Markdown 补充语义，按需提供轻量解析和检查。组合 Packaging 清单 Schema，扩展校验器与场景声明，仅实际解析时依赖必要实现。公开协议独立版本，兼容新增可选字段，破坏性变更显式迁移。
  - [ ] 校验器以包身份和包内名称定位，声明公开导出、协议范围、适用对象、能力、前置和检查范围。领域在包内维护稳定规则编号。统一 Python 与 CLI 调用语义。请求含契约版本、请求 ID、场景、目标、范围、上下文、能力及版本化领域扩展。分离目标身份、物理位置、检查范围与允许读取范围。分别记录规则和来源版本、实际内容摘要，支持未提交快照。
  - [ ] 按对象、规则、断言保留全部结论、稳定诊断码、定位、修复建议与最小证据。区分 PASS、FAIL、UNVERIFIED、NOT_RUN、NOT_APPLICABLE，跨层单向 LAYER_CROSS 保留为领域标记。严重程度、必需性与执行状态分别表达。异常、超时、取消单列，受影响项记未执行或待核实。记录预期、实际、排除、未知及缺口，未知全集不得宣称全量覆盖。
  - [ ] `engine/` 按 discovery、scenarios、scope、planning、execution、adapters、results、coverage、interfaces、tests 组织。依赖 Contracts，公开 discover、plan、validate、aggregate，对应 `validate list/plan/run/aggregate`。独立输出标准 JSON，按需调用 Reporting，显式要求的报告无法交付时单报错误并保留校验结论。
  - [ ] 从已激活安装包清单构建注册表，清单或激活版本变化后重建。研发源码显式选择。重名冲突或协议不兼容隔离并报告。按单项、领域场景、通用组合或自定义请求解析条件及必需性，自定义范围不得冒充正式验收。领域解析业务对象与适用性。只在授权范围内读取依赖，计划预览列明版本、依赖、范围、排除及缺口。
  - [ ] 分离结果依赖、顺序约束与共享只读输入，禁止隐式递归调度。报告完整循环路径，阻断受影响项，继续独立检查。仅在单次执行内合并身份、版本、目标、范围、参数及基线等价的检查，保留各场景归属。默认串行，声明允许后受控并发。按需选进程内或子进程，强制超时用子进程，仅有限重试明确允许的暂时性异常。快速失败、取消和前置阻断保留 NOT_RUN。
  - [ ] Engine 校验结果完整性，保留重复、冲突和多条诊断。必需检查缺失、无返回或不可核实记未完成，可选缺失另报。明确允许且已核实的空范围才可通过。不适用须说明原因。源变化时重新核验或列为待核实。整体 FAIL 退出 1 优先于 INCOMPLETE 退出 2，全部必需检查满足才 PASS 退出 0。保留失败之外的全部缺口。只读执行，修复与业务验收归调用方。
  - [ ] `reporting/` 按 inputs、views、selection、formats/{terminal,json,markdown,html}、profiles、privacy、output、interfaces、tests 组织。仅需 Contracts 及所用基础能力，离线消费标准结果，公开 `validation-report formats/render/export/compare`。JSON 遵循标准契约，人读格式共享展示模型，按 compact、standard、detailed 展示。稳定排序、筛选和合并仅影响展示，保留原始结论、计数、来源与未完成范围。
  - [ ] Reporting 维护报告模板，复用 Writing。Markdown 七章为结论、范围、统计、失败诊断、未完成与覆盖缺口、执行基线、附录。HTML 可选、自包含、离线筛选折叠并安全转义。人读和机器输出均按最小披露保护路径、凭证与正文。默认标准输出，显式导出文件。按规则、目标、断言比较新增、解决、持续、状态与覆盖变化，未复查不得标为解决，不可比项单列。
  - [ ] 从清单发现并调度公开只读校验器，分别报告本地和跨库覆盖、未核实目标与缺项，未执行不得计为通过。按需接入 Development 四个包的契约检查，源码依赖扫描归 `dev/tooling/`。按场景调度 Authoring 公开校验器，分别报告阶段验收与跨阶段缺口，机器校验不代替事实核验。分别调度 Scanning、Navigation、Blocks 公开校验器，区分候选统计、导航验收与未覆盖范围。按需调度 SDX 各包公开校验器，汇总 Shared 交接、阶段引用、Decision 有效性和 Authoring 摘录复核结果。 结构归 Instance，类型、关系与基数归 Ontology，跨库身份、引用与归属归 Federation。Distribution 自管最小安装与修复检查，按需接入平台，避免引导循环。
  - [ ] Engine 适配公共旧协议，领域转换专属语义。为 validate-knowledge.sh、构建提取、联邦写入、升级、SDX 和研发回归保留薄入口，明确弃用条件。旧退出码 0 不证明验收完成，未知信息不得补造。包内独立自测，跨包组合及领域接入归 `agent/dev/integration/`，覆盖最小安装、离线报告、协议兼容、缺包、异常隔离、来源不可读、历史入口及独立升级。
- [ ] **补充 `kn-ontology` 的任务编排设计**（增量实施计划完成后）。Skill 负责意图、授权和命令组合，分别调用 Instance 与 Federation 生成标准实体批次，再交独立 CLI 执行。核心模块和 CLI 均不得回调 Skill 私有实现。
- [ ] **补充 `kb-link` 的联邦操作编排设计**（增量实施计划完成后）。Skill 确认范围和授权，调用 Federation 公开接口预览、执行与复验建联、换父、注销、消费登记、槽位修复和链接改写，按恢复记录接续或显式回滚。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 SDX 模块化设计文档**。仅更新设计，不迁移源码、技能或交付物。
  - [ ] 在 `agent/DESIGN.md` 区分包依赖和交付物传递，在 `agent/modules/sdx/README.md` 汇总十个独立发布包的职责、依赖矩阵、产物归属及交接图。根目录仅导航。各包 README 写到文件级，逐项注释职责，合并共同读写的内容，按需设置目录。
  - [ ] 十个模块包支撑 11 个技能。九个交付入口复用八个阶段模块，另设决策管理与跨阶段审查。架构和功能规约共享 Architecture。先核验 ASD 设计快照供 FUNCTION 编写，再核验含全部必要规约的完整交付快照。技能负责交互、授权和编排。各包公开版本化契约、Python 接口和只读校验命令，按实际调用声明能力依赖，消费产物无需安装生成方实现。区分包、公开契约、数据格式、模板版本。正式模板、规范、字段与局部校验同归产物模块，自检项归校验器和 Skill 清单。旧格式只读识别，显式迁移，稳定编号不重排或复用。
  - [ ] `shared/` 以 identity、artifacts、layout、lifecycle、traceability、handoff、profiles 分管身份、产物注册与版本、路径、状态、追溯、交接及适配。模型独立于 Markdown，各阶段组合公共契约并定义专有命名。知识库 IDEA-ID 用 `{YYMMDD}-{slug}`，领域及 ADR 独立编号。Analysis 与 Feature 同链，PRD 起含 FUNCTION 显式声明 `mvp_phase: MVP-{N}`，N 为正整数。
  - [ ] Shared 区分会话确认、产物审批和基线有效性。阶段按需采用 draft、review、approved、superseded、withdrawn。各产物只维护直接引用及身份、版本和摘要，按需派生追溯图、覆盖矩阵和反向影响。基线分 valid、stale、unverified，变化时重审受影响范围，不自动改写状态。区分必需、条件、可选及等价输入，按交接目标判定就绪。
  - [ ] `domains/` 按 model、inputs、methods、artifacts/{domain-map,domain}、traceability/{value-chains,capabilities,product-lines,views}、profiles 组织。DOMAIN-MAP.md 总览价值链与领域，DOMAIN-{BD-ID}.md 分定位、价值链、子域与能力、范围、协作、产品线六章。支持候选划分、递归拆分、可选 DDD 分类、重叠与缺口检查、系统多对多映射。公司层绑定已核实的 VC、BD、BSD-L1、CAP，解决方案层维护 PL、BSD-L2。新实体交 Authoring，领域文档与本体分开。
  - [ ] `solution/` 按 model、inputs、methods、business-architecture/{capabilities,product-lines,systems,interactions,data-ownership}、delivery/{packages,milestones,rollout,acceptance}、artifacts/solution、evolution/{lineage,inheritance,comparison,migration}、traceability、handoff、profiles 组织。七章覆盖背景目标、范围约束、影响冲突、方案比较与业务架构、风险决策、试点验收与交接、附录。区分提议与已核实关系，复用 SYS，核对 PL→BL→BSD-L1、BSD-L2→BSD-L1、TS→TPL。
  - [ ] Solution 系列标识独立于 SLN。每版独立 IDEA-ID 和完整正文，parent 仅指前版，单后继、无环、无断链，历史版本保持不变。区分最新草稿和生效版本。交付包可交给多个 Analysis，独立于 MVP 和需求链编号。
  - [ ] `analysis/` 按 model、inputs、methods、impact、risks、planning、artifacts/analysis、traceability、handoff、profiles 组织。原始需求、方案或变更均可进入，支持系统与应用、快速与标准及深入分析。七章覆盖问题目标、角色场景与范围、影响冲突、方案、风险决策、里程碑与交接、术语来源与技术线索。稳定引用 P/G/SC/C/R/Q/M，区分事实、假设、目标、决策和缺口。§6.1 每个 M{n} 写明短名、范围、前置、交付及验收，追溯目标，FR、BR、MVP 留给 Feature。分析确认与交接就绪分开。
  - [ ] `feature/` 按 inputs、capabilities、requirements/{functional,rules,nonfunctional,acceptance}、prioritization、dependencies、planning、risks、artifacts/feature、traceability、handoff、profiles 组织。承接同链已确认 Analysis，六章为背景、功能、非功能、MVP 计划、依赖风险、附录。FT 可选，FT/FR/BR/NFR 至少三位编号。每项 FR 可独立验证，归一个业务模块和原始里程碑，已承诺项唯一分配 MVP，可跨里程碑组合，延期与排除显式登记。
  - [ ] Feature 专属 BR 随 FR，共用规则仅在 §2.2 定义一次，区分规则优先级和 P0–P3 交付优先级。§4.1 为分配依据，核对 §4.2 明细，§4.3 从 FR 派生无环 MVP 硬依赖。逐 MVP 交接目标、FR/BR/NFR 范围、优先级、依赖和排除项。
  - [ ] `prd/` 按 inputs、product、processes、interactions、use-cases、stories、rules、data、nonfunctional、acceptance、artifacts/prd、traceability、handoff、profiles 组织。每 MVP 一份，父产物 FEATURE。十一章为概述、流程、交互、UC、US、模块、规则、数据字典与状态、NFR、AC/NAC、附录。适配交互、服务、平台、数据场景。继承 FT/FR/BR/NFR，稳定标识 FLOW 及步骤、UC、US、EX、可选 IR、AC/NAC。US 引用 UC，反向派生，FR 与 US 多对多，默认取最高优先级。GWT 示例与正式验收分开，新增业务限制退回 Feature，分别向架构、详设、测试交接。
  - [ ] `architecture/` 按 inputs、drivers、decomposition、views/{context,logical,domain,interaction,integration,data,deployment,security,operations,diagrams}、specifications/{model,identity,allocation,contracts,publication,consumption,evolution,validation}、decisions、rollout、artifacts/{asd,function}、traceability、handoff、profiles 组织。单包分 authoring、consumption、validation 能力。系统联邦与应用本地两种模式。ASD 三章为概述与 DD、视图与演进、分配与规约交接，明确各 FR 主责、参与方、提供方及消费方。
  - [ ] **每份正式 ASD 必须至少有一份 FUNCTION，单服务同样必选**。FUNCTION 以 ASD 为父，ASD 以 PRD 为父。按 APP 分配，可按 MS 和规约标签拆分，逐份核对元数据归属。六章为范围归属、业务语义、FR/US/NFR、UC/EX 协作、接口事件数据与重试契约、AC/NAC 验收交接。对外字段、错误和兼容性由唯一提供方定义，可指定 OpenAPI、AsyncAPI 或 IDL 为机器契约真源。
  - [ ] ASD 与 FUNCTION 独立版本，单独计算 ASD 设计基线避免循环摘要，另验完整快照。优先显式指定来源，再由 Federation 定位，只读消费原件，不复制或隐式操作 Git。记录各来源身份、归属、URI、时间、SHA-256、发布与链接状态。允许已确认的未提交快照。区分编辑、兼容、破坏及重新分配，漂移或不可读阻断受影响交接，旧版缺 FUNCTION 仅供只读分析。
  - [ ] `design/` 按 inputs/{requirements,specifications,knowledge,codebase,baselines}、structure、interfaces、domain、data、consistency、quality、implementation、decisions、artifacts/dsd、traceability、handoff、profiles 组织。每应用每 MVP 一份 DSD，调用 Architecture 消费能力，specifications 可绑定多份 FUNCTION，核验归属与摘要。兼容读取旧单父引用，缺 FUNCTION 禁止正式交付，ASD 不可替代。
  - [ ] DSD 三章为目标与基线、详细设计、附录与交接。DD/CMP/API/LOGIC/EVENT/JOB/TBL/CFG 追溯上游，覆盖状态、DDL、缓存、事务、并发、幂等、补偿、性能、安全、韧性、可观测性与上线。design-assets 按需补充实现细节，外部契约仅引用。按技术栈启用 Engineering，编码和测试分别判断就绪。
  - [ ] `testing/` 按 inputs、strategy、methods、cases/{model,functional,interfaces,rules,exceptions,performance,security,consistency,compatibility}、regression/{impact,selection,suites}、data、environments、coverage、readiness、automation、artifacts/tdd、traceability、profiles 组织。系统或应用每 MVP 一份 TDD，以 PRD 为父，按需消费 ASD、FUNCTION、DSD 和基线，缺详设时限定需求覆盖并列出盲区。六章为概述、用例、数据、环境、就绪与覆盖及自动化、附录，可拆 test-assets/{cases,datasets,suites,mappings}。
  - [ ] 测试方法独立于层级与类型。稳定 TC 及 API/BR/EX/PERF/SEC/CONS/COMPAT 分类，兼容旧 REG。逐项追溯 AC/NAC，用例必须具备动作与断言，可按风险合并验证。回归套件复用用例，与脚本多对多映射，显式导出框架无关数据。区分需求、验收、实现设计覆盖与执行率、通过率，注明分母和排除，零分母记不适用。阈值按 Profile 采纳 Engineering。
  - [ ] 外部执行结果关联测试设计、需求、实现构建及环境基线，保留 passed、failed、blocked、not-run、skipped、error。区分设计就绪、执行就绪、退出条件和发布审批，例外不改变结果。产品执行证据、Skill 评测及研发回归分别管理。
  - [ ] `decision/` 按 model、assessment、resolution、lifecycle、artifacts/{adr,context}、traceability、handoff、profiles/{common,knowledge}、validation、tests 组织。公开 assessment、resolution、lifecycle、authoring、registry、traceability、validation，支持独立使用。业务取舍归 Qn，阶段取舍归 DD，各阶段按长期影响、撤销成本、公共承诺、安全合规识别 ADR。改变业务或集成边界回 Analysis。Architecture、Design 的持久 DD 必须复用或发起 ADR。
  - [ ] ADR 以归属库或项目稳定 ID 加本地 ADR-{序号} 定位，至少三位、不复用。分开表达类别、业务归属、适用范围及稳定 topic。四层按实际影响归属，写前查重，同结论复用，冲突须裁决，遵循上层强制约束，例外需授权。正文六章为背景问题、驱动因素、方案比较、决策理由、影响后果、关联演进。无替代方案时说明原因。
  - [ ] 新 ADR 默认 Proposed，可转 Accepted、Rejected、Withdrawn。记录审批人、时间、依据，允许明确批准后同轮生效。Accepted 可废弃为 Deprecated，两者均可转 Superseded。实质变更新建 ADR，支持无环拆分与合并，替代获批且范围完整后生效。旧记录只读，迁移不得补造审批证据。
  - [ ] ADR 正文为权威，CONTEXT.md 派生分类、编号、要点、状态、范围、主要来源、替代关系及 ADR 链接。显式预览差异和重建，重号、解析失败或扫描不全时禁止覆盖。阶段校验具体引用位置及关联，Decision 查编号、文件、登记、审批与适用性。仅阻断依赖未决、冲突、失效、占位或无法核实决策的交接。复用 Shared 分析影响，按需投影到 Ontology。
  - [ ] 以独立安装、契约兼容、缺失输入、基线漂移、跨库同号、替代循环与台账重建验证模块边界。模块自测归各包，跨阶段端到端测试归 `agent/dev/integration/`。覆盖从 Analysis 到 TDD 的完整链路、单服务缺 FUNCTION 阻断及多规约消费。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 Skills 设计文档**。在 `agent/skills/README.md` 维护完整命令清单及带注释的扁平目录树，在 `agent/skills/routing.md` 维护技能族、意图分流与协作协议。按五个命令族核对 34 个技能。架构视图按分发、文档编写与维护、知识生产与维护、联邦协作、索引导航、本体与图谱、SDX 七域说明能力归属。Validation、Bootstrap 通过公开能力复用。
  - [ ] Agent 管理（5）。`agent-install` 安装与按锁复现，`agent-upgrade` 合并本仓及第三方技能升级，按来源分别计划、授权、执行、验收与恢复。`agent-repair` 恢复原基线，`agent-remove` 按归属卸载，`agent-publish` 仅提供组合发行入口，随组合发行获授权的变化包，各包独立版本。
  - [ ] 知识库管理（5）。`kb-install` 初始化和配置，`kb-upgrade` 对齐已有库，`kb-reset` 分 generated、structure、full 三级，分别重建派生资源、保留正文重置结构、完整重置。full 保留库身份与联邦关系，须完整备份、核验恢复能力并取得专项覆盖授权。`kb-publish` 发布四层知识库，`kb-link` 统一管理联邦关系、检查、修复和恢复。
  - [ ] 知识管理（9）。`kn-agent` 消费已落盘索引维护根 README、AGENTS。`kn-index` 支持普通仓库和知识库，负责索引指南及扫描基线。`kn-tag` 维护词表、标记和摘录，`kn-extract` 从原始材料提取，`kn-distill` 按联邦归属逐层蒸馏。`kn-archive` 归档章节并结清要点，`kn-build` 构建和定向维护实体、引用及局部导航，不推进扫描基线。`kn-ontology` 单入口分操作管理模型、校验、图谱构建与查询。`kn-review` 只读审查知识事实、语义与来源。
  - [ ] 通用文档（4）。`doc-merge` 合入既有目标，`doc-revise` 定向修订和关联同步，`doc-simplify` 保持语义优化表达，`doc-review` 只读审查文档质量。普通新建沿用 Agent 通用能力。按变更语义确定唯一主责入口，涉及领域事实、受管结构或专有契约时交所属领域。
  - [ ] SDX（11）。`sdx-domain-division` 划分业务域并维护总图和分域文档，`sdx-solution` 交付解决方案，`sdx-analysis` 明确目标与里程碑，`sdx-feature` 拆分功能和规划 MVP，`sdx-prd` 细化单期需求。`sdx-architecture` 负责 ASD 和职责分配，`sdx-function-spec` 独立编写 FUNCTION，`sdx-design` 交付应用详设，`sdx-test` 负责测试设计，不执行测试。`sdx-decision` 复用 Decision 管理 ADR 及台账，`sdx-review` 只读审查跨阶段追溯、覆盖和交付就绪。
  - [ ] 同一对象的相关操作分别授权和验收。阶段间由用户发起下一步，不增加跨阶段组合技能。逐项核对原 26 个入口及新增意图，迁移时直接替换旧名，不保留别名或兼容技能。同步路由、平台发现、清单、评测、文档和自动化引用，保留发布标记、索引锚点和交付物身份。验收无命令名分流、相邻意图、只读越权、独立安装、失败接续和升级兼容。
  - [ ] 每个可发布 Skill 必含 SKILL.md 与 manifest.yaml，声明直接依赖、必要能力和契约范围，独立发版。agents/ 只放平台适配。references/ 按需提供 README、workflow、gates、parameters、quality-checklist、anti-patterns、gotchas，复杂交接另设 handoff.md。共用流程引用 Collaboration。跨技能仅按意图、上下文和交付物契约交接。
  - [ ] assets/ 仅放交互示例和提示材料，正式模板、分析方法及业务规则归领域模块。scripts/ 限参数转换、平台适配和薄编排。tests/ 承载确定性编排回归，evals/ 承载专属用例、判分、失败分析与校准，按 Development 约定验收运行及研发资源隔离。

- [ ] **待《Agent 架构 Grill 增量实施计划》全部完成后，更新 dev 研发基础设施设计文档**。在 `agent/dev/README.md` 维护五类目录职责、独立研发入口及执行矩阵，各类 README 说明执行范围和验收口径。Development 维护可复用规范与模型，dev 负责本仓执行。
  - [ ] `testing/` 按 runner、registry、profiles、assertions、fixtures、environments、reporting、tests 和 run.sh 组织。包声明测试入口，仓库注册组合及集成矩阵。Quick、Full、Release 分级执行，Affected 按变更和依赖图动态选择。测试、评测框架和工具自身的确定性测试纳入回归。涉及写入和故障注入的测试独立于只读校验。
  - [ ] `evaluation/` 按 discovery、runner、environments、evidence、grading、analysis、calibration、baselines、comparison、reporting、profiles、tests 和 run.sh 组织。scenarios/ 维护跨技能路由、交接、知识生产、SDX 及分发授权行为。跨技能路由覆盖多个技能同时匹配的场景，意图无法唯一确定时允许先澄清。逐例记录期望与实际选择，标明误触发或漏触发，分别统计显式调用成功率和自然语言路由正确率。按技能与用例版本、模型、运行条件比较已确认基线。行为评测独立运行，发行组合关键门禁，确定性测试通过不得替代未执行的行为评测。
  - [ ] `integration/` 按 architecture、modules、skills、knowledge、sdx、validation、distribution、compatibility、platforms、scenarios、fixtures 和 matrix.py 组织。验证真实跨包调用、交付物交接与安装环境，Testing 注册调度。覆盖源码树与隔离安装树、当前及代表性兼容版本、最低支持和明确不兼容版本。单包内部或模拟外部接口的测试留在包内。
  - [ ] `migrations/` 通过 registry.yaml 登记计划中、可执行、已完成、历史归档及已停用状态。每项仓库级一次性迁移按需提供说明、预览、执行、核验、恢复、历史样本及专项回归。历史迁移默认禁用，人工参考样例与有效测试隔离，产品可复用迁移归所属领域。
  - [ ] `tooling/` 按 architecture、manifests、references、inventory、generation、release、maintenance、tests 组织。依照 Development 规范审计导入、声明、循环、边界、公开资源、职责归属及研发依赖，报告未覆盖范围。知识校验、联邦写入和实体转换等正式实现归还领域包。
  - [ ] 运行数据统一写入可配置、默认不纳入版本控制的研发运行目录，按 testing、evaluation、integration、reports、workspaces、cache、temporary 隔离。包内保留最小独立样本，共享样本归对应研发设施。经确认的固定样本和基线可随版本审阅，敏感证据独立管理。
