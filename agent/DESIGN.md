# Agent 模块化架构设计

本文是 Agent 的最终目标架构总体设计，面向模块维护者、Skill 作者、安装与发行负责人。设计目标是从同一入口定位能力所属模块组、公开契约、运行依赖、交付边界、独立升级条件与恢复要求。

> **范围声明**：本文仅写最终目标设计，不叙述实施过程，不伪造已落地入口。下文目录树与模块路径均是目标态设计；目标模块包 README 已随本规格落盘为设计文档，运行实现、清单、锁、制品与运行时验证尚未迁移/执行。未落地的实现文件只用文本标注，不创建可点击链接。

目录均相对 `agent/`。当前可点击的现行入口仅有：[Agent 入口](README.md)、[技能清单](skills/README.md)、[共享工作流路由](skills/routing.md)、[知识模块入口](modules/knowledge/README.md)、[协作执行入口](modules/core/collaboration/contracts/README.md)、[Markdown 文档规范](modules/core/writing/contracts/documents/markdown.md)、[工程规则入口](modules/core/engineering/contracts/CONVENTIONS.md) 和 [测试环境与入口](dev/testing/README.md)。

- [设计依据与边界](#设计依据与边界)
- [整体架构与四类关系图例](#整体架构与四类关系图例)
- [目标目录树与逐项职责](#目标目录树与逐项职责)
- [发布单元计数](#发布单元计数)
- [领域职责与依赖矩阵](#领域职责与依赖矩阵)
- [技能编排与跨模块交接](#技能编排与跨模块交接)
- [版本、安装与发行](#版本安装与发行)
- [架构验收](#架构验收)

## 设计依据与边界

设计优先级依次为职责正交、模块独立、人类可读、AI 按需加载。架构保持单仓，按领域分组、按能力组织独立包，统一发现模块与技能。

- **单仓与安装树同构**：`skills/` 编排用户命令与工作流；`modules/` 维护领域契约、公开能力与实现；`dev/` 只承载本仓研发设施。安装树保留 `modules/`、`skills/` 同构布局。
- **独立发布单元**：模块包与技能包各自提供 `manifest.yaml`，声明 `kind`、`name`、`version`、直接依赖、公开能力、兼容范围与分发资源；分别独立发布、安装和升级。
- **公开契约边界**：所有包只消费公开契约及公开资源；实际调用必须声明直接依赖。模块不得反向依赖 Skill；正式运行不得依赖 `dev/`；Skill 不得跨包访问私有实现或内嵌领域实现副本。
- **版本分层**：包版本、清单格式、公开契约、模型、Profile、文档布局、存储格式与知识库发布点分别管理版本和兼容性，不能以日期相近代替兼容判断。
- **稳定领域语义**：四层知识库的实体 ID、跨库引用、`requirements/REQUIREMENT-{IDEA-ID}/` 路径和业务产物语义保持稳定。
- **目标数量口径**：统一目标为 **104 个独立发布单元 = 70 个模块包 + 34 个技能包**；导航目录、`agent/dev/`、发行组合和引导资源集合不另计。104 是最终目标发布单元数量，不代表当前源码已经完成拆包。

## 整体架构与四类关系图例

下图位于逐项注释目录树之前。所有箭头从**调用方 / 消费方 / 使用方**指向**提供方 / 依赖方 / 生成方**，方向不得反向阅读。

| 关系 | 记号 | 箭头方向 | 语义与约束 |
| --- | --- | --- | --- |
| 运行依赖 | 实线箭头 `-->` | 调用方 → 提供方 | 正式运行时实际调用或定位的公开契约/公开资源；必须声明直接依赖。静态声明、启用能力闭包及安装组合分别检查运行依赖环，运行依赖必须无环 |
| 研发依赖 | 点线箭头 `-.->` | 研发使用方 → 研发提供方 | 仅用于构建、测试、评测、集成或审计；不得进入正式运行闭包。`dev/` 可研发依赖模块或技能，模块和技能不得在正式运行中依赖 `dev/` |
| 动态能力调用 | 加粗点线箭头 `==>` | 调用方 → 能力提供方 | 调用方通过公开注册与发现协议按声明查找并调用已安装能力，不静态依赖全部提供方；缺少能力时明确报告，不隐式安装或替换 |
| 交付物消费 | 带标签虚线箭头 `-. 消费交付物 .->` | 下游消费方 → 上游交付物定义方 | 只消费公开交付物语义、格式或只读契约，不要求安装其生成方；若实际调用解析实现，仍须另行声明运行依赖 |

```mermaid
flowchart TD
    subgraph SKILLS["skills/ 用户命令与工作流（34 个技能包）"]
        SK_DIST["Agent 环境与发行 5"]
        SK_KB["知识库管理 5"]
        SK_KNOW["知识内容与导航 9"]
        SK_WRITE["通用文档 4"]
        SK_SDX["SDX 规约驱动交付 11"]
    end
    subgraph CORE["modules/core 通用基础与协作（28 包）"]
        FOUND["Foundation 9"]
        ENG["Engineering 5"]
        DEV["Development 4"]
        COLLAB["Collaboration 9"]
        WRITE["Writing 1"]
    end
    subgraph KNOWLEDGE["modules/knowledge 知识模型与维护（23 包）"]
        ONTO["Ontology 5"]
        INST["Instance 4"]
        FED["Federation 1"]
        AUTH["Authoring 10"]
        INDEX["Indexing 3"]
    end
    subgraph SDX["modules/sdx 需求交付契约（10 包）"]
        SDX_G["SDX 10"]
    end
    subgraph PLATFORM["modules/platform 校验与分发（9 包）"]
        VAL["Validation 3"]
        DIST["Distribution 6"]
    end
    subgraph DEVFAC["dev/ 本仓研发设施（不计发布单元）"]
        TEST["Testing / Evaluation / Integration / Migrations / Tooling"]
    end

    %% 运行依赖：实线，调用方 → 提供方
    SK_DIST --> DIST
    SK_DIST --> FOUND
    SK_DIST --> COLLAB
    SK_KB --> DIST
    SK_KB --> FED
    SK_KB --> INST
    SK_WRITE --> WRITE
    SK_WRITE --> FOUND
    SK_KNOW --> ONTO
    SK_KNOW --> INST
    SK_KNOW --> FED
    SK_KNOW --> INDEX
    SK_KNOW --> AUTH
    SK_KNOW --> WRITE
    SK_KNOW --> FOUND
    SK_SDX --> SDX_G
    SK_SDX --> INST
    SK_SDX --> COLLAB
    SK_SDX --> VAL
    AUTH --> FED
    AUTH --> INST
    AUTH --> ONTO
    AUTH --> COLLAB
    FED --> INST
    FED --> ONTO
    INST --> ONTO
    INST --> FOUND
    INDEX --> FOUND
    INDEX --> COLLAB
    INDEX --> WRITE
    ONTO --> FOUND
    FED --> FOUND
    AUTH --> FOUND
    SDX_G --> ONTO
    SDX_G --> INST
    SDX_G --> FED
    SDX_G --> COLLAB
    SDX_G --> FOUND
    DEV --> FOUND
    COLLAB --> FOUND
    WRITE --> FOUND
    VAL --> FOUND
    DIST --> FOUND
    DIST --> COLLAB
    DIST --> ONTO

    %% 运行依赖续：工程规范、开发规范与公共基础
    ENG --> WRITE
    ENG --> COLLAB
    DEV --> FOUND
    DEV --> COLLAB
    DEV --> WRITE
    %% 研发依赖：点线，研发使用方 → 研发提供方
    TEST -.-> DEV
    TEST -.-> VAL
    TEST -.-> INST
    TEST -.-> AUTH
    TEST -.-> DIST

    %% 动态能力调用：加粗点线，通过公开注册协议按需发现
    VAL ==> ONTO
    VAL ==> INST
    VAL ==> SDX_G
    DIST ==> FOUND
    SK_DIST ==> DIST

    %% 交付物消费：虚线，消费者 → 交付物定义方
    INDEX -. 消费交付物 .-> INST
    AUTH -. 消费交付物 .-> SDX_G
    SDX_G -. 消费交付物 .-> INST
    TEST -. 消费交付物 .-> SDX_G
```

> 上图以模块组为阅读粒度；精确到包的依赖以各模块组 README、独立包 README 与 `manifest.yaml` 为唯一维护点。图中不存在模块到 Skill 的运行箭头，也不存在正式运行到 `dev/` 的箭头。所有实线运行的直接依赖必须显式声明；动态发现走公开注册协议；交付物消费无需安装生成方，若调用解析实现则追加运行依赖。运行依赖图中不得出现环；静态声明、启用能力闭包与安装组合分别审计。

## 目标目录树与逐项职责

以下为**最终目标态**目录树，所有条目均带职责注释。带“目标/未落地”的路径只作为目标说明，不得当作可点击入口；导航目录、`dev/`、发行组合和引导资源不另计发布单元。

```text
agent/                                      # Agent 协作资源根目录
├── README.md                               # 现行 Agent 资源入口（详见文首可点击入口）
├── DESIGN.md                               # 本文件：最终目标架构与验收契约
├── modules/                                # 独立模块包总目录（目标态）
│   ├── README.md                           # [目标/未落地；任务 03] 能力导航与模块分组入口
│   ├── core/                               # 通用基础、工程、开发、协作与写作（28 包）
│   │   ├── foundation/                     # Foundation 导航目录（不计数；目标/未落地）
│   │   │   ├── common/                     # 通用基础导航目录（不计数；目标/未落地）
│   │   │   │   ├── runtime/                # [包 1] 环境与进程基础，可脱离 Agent 使用
│   │   │   │   ├── filesystem/             # [包 2] 路径、文件摘要、备份、原子替换、本机文件锁
│   │   │   │   ├── logging/                # [包 3] 日志与输出流基础
│   │   │   │   ├── git/                    # [包 4] Git 仓库操作；内部仅依赖 runtime
│   │   │   │   └── markdown/               # [包 5] Markdown 语法、有效正文区域、章节边界解析
│   │   │   └── agent/                      # Agent 基础导航目录（不计数；目标/未落地）
│   │   │       ├── workspace/              # [包 6] 工作区发现与上下文；依赖 filesystem、config
│   │   │       ├── config/                 # [包 7] 配置读写与公共结构校验；依赖 filesystem
│   │   │       ├── resources/              # [包 8] 公开资源定位；依赖 filesystem
│   │   │       └── cli/                    # [包 9] 统一命令契约、发现、参数路由、帮助、兼容
│   │   ├── engineering/                    # 工程规范导航目录（5 包；目标/未落地）
│   │   │   ├── common/                     # [包 10] 通用架构、DDD/六边形、设计、编码、构建、测试、Git 审批
│   │   │   └── stacks/                     # 技术栈导航目录（不计数；目标/未落地）
│   │   │       ├── languages/java/         # [包 11] Java 架构到包结构、版本与检测规则
│   │   │       ├── frameworks/spring/      # [包 12] Spring 框架用法、版本与检测规则
│   │   │       ├── middleware/dubbo/       # [包 13] Dubbo Spring 集成与检测规则
│   │   │       └── build-tools/maven/      # [包 14] Maven 编译、打包、依赖与检测规则
│   │   ├── development/                    # 开发规范导航目录（4 包；目标/未落地）
│   │   │   ├── packaging/                  # [包 15] 清单、身份、版本、依赖、能力、导出、派生产物契约
│   │   │   ├── modules/                    # [包 16] 模块布局、边界、接口与脚手架规范
│   │   │   ├── skills/                     # [包 17] Skill 最小结构、布局、路由与编排规范
│   │   │   └── evaluation/                 # [包 18] 行为评测模型、断言、证据、判分、校准
│   │   ├── collaboration/                  # 协作协议导航目录（9 包；目标/未落地）
│   │   │   ├── interaction/                # 交互协议导航目录（不计数；目标/未落地）
│   │   │   │   ├── questioning/            # [包 19] 逐问与分轮批量提问策略
│   │   │   │   ├── clarification/          # [包 20] 意图澄清；依赖 questioning
│   │   │   │   ├── grilling/               # [包 21] 决策挑战与收敛；依赖 questioning
│   │   │   │   └── authorization/          # [包 22] 授权范围、复用、失效、撤回
│   │   │   ├── workflow/                   # 工作流协议导航目录（不计数；目标/未落地）
│   │   │   │   ├── model/                  # [包 23] 流程状态、动作、转换、Profile 公共结构
│   │   │   │   ├── cycle/                  # [包 24] 完整单元推进；依赖 model/auth/clarification/grilling
│   │   │   │   └── light-flow/             # [包 25] 轻流程动作；依赖 model、authorization
│   │   │   └── session/                    # 会话材料导航目录（不计数；目标/未落地）
│   │   │       ├── todo/                   # [包 26] 待办生命周期与未闭合事项
│   │   │       └── artifacts/              # [包 27] 会话材料存放、引用隔离与公开校验
│   │   └── writing/                        # [包 28] 文档分类、Markdown 体例、精简与一致性
│   │       ├── common/                     # [目标/未落地] 受众、结构、语言、精简、一致性规则
│   │       ├── formats/                    # [目标/未落地] A/B/C 分类、Markdown 与入口文档体例
│   │       ├── profiles/                   # [目标/未落地] 默认/领域/Skill/本次要求逐层配置
│   │       └── quality/                    # [目标/未落地] 机器校验与语义审查契约
│   ├── knowledge/                          # 知识模型、实例、联邦与维护（23 包）
│   │   ├── ontology/                       # 本体导航目录（5 包；目标/未落地）
│   │   │   ├── model/                      # [包 29] 元本体、知识库元模型、领域扩展、标准实体契约
│   │   │   ├── engine/                     # [包 30] 模型组合、图构建、校验、推理、溯源、流水线
│   │   │   ├── storage/                    # [包 31] 读写接口、SQLite 图/全文存储与完整性检查
│   │   │   ├── query/                      # [包 32] 实体、遍历、检索、统计、溯源、只读查询
│   │   │   └── cli/                        # [包 33] 本体标准批次命令、输出协议、可选依赖检查
│   │   ├── instance/                       # 实例导航目录（4 包；目标/未落地）
│   │   │   ├── identity/                   # [包 34] 限定身份构造、解析、宿主链消歧、核验
│   │   │   ├── document/                   # [包 35] 逻辑实体、OKF/Markdown、Profile、局部无损读写
│   │   │   ├── exchange/                   # [包 36] 标准实体批次导出、交换契约、覆盖范围
│   │   │   └── cli/                        # [包 37] 身份、文档、批次命令与公开接口编排
│   │   ├── federation/                     # [包 38] 联邦拓扑、清单、跨库引用、槽位、恢复、CLI
│   │   ├── authoring/                      # 知识维护导航目录（10 包；目标/未落地）
│   │   │   ├── authoring/                  # 公共维护能力导航目录（不计数；目标/未落地）
│   │   │   │   ├── governance/             # [包 39] 来源、候选事实、冲突检测、核验裁决
│   │   │   │   ├── overview/               # [包 40] 三列 overview、增量、生命周期、模板
│   │   │   │   └── handoff/                # [包 41] 最小变更计划、检查点、快照、恢复适配
│   │   │   ├── production/                 # 知识生产导航目录（不计数；目标/未落地）
│   │   │   │   ├── extract/                # [包 42] 来源接入、分段、筛选、提取、候选映射
│   │   │   │   ├── distill/                # [包 43] 逐级蒸馏、采集、抽象、聚合、分层 Profile
│   │   │   │   ├── archive/                # [包 44] 章节归档、局部写入、结清、交接
│   │   │   │   └── build/                  # [包 45] 已归档章节构建、导航贡献、验收、重建
│   │   │   └── maintenance/                # 知识维护导航目录（不计数；目标/未落地）
│   │   │       ├── merge/                  # [包 46] 合并、结构/语义比较、决议、受保护执行
│   │   │       ├── revise/                 # [包 47] 修订、链式同步、事实与结构修订
│   │   │       └── tag/                    # [包 48] 关键词检索标记、候选附录、摘要维护
│   │   └── indexing/                       # 索引导航目录（3 包；目标/未落地）
│   │       ├── scanning/                   # [包 49] 扫描范围、覆盖缺口、增量基线
│   │       ├── navigation/                 # [包 50] 导航贡献、模板渲染、受管导航、完整验收
│   │       └── blocks/                     # [包 51] 受管区块、标记、归属、局部更新、原子替换
│   ├── sdx/                                # 需求交付契约（10 包；目标/未落地）
│   │   ├── shared/                         # [包 52] IDEA-ID、路径、身份、生命周期、追溯、交接
│   │   ├── domains/                        # [包 53] 候选领域、正式业务实体总图与分域关系
│   │   ├── solution/                       # [包 54] 解决方案、版本链、跨系统承接
│   │   ├── analysis/                       # [包 55] 需求分析、目标、范围、里程碑
│   │   ├── feature/                        # [包 56] 特性分解、FR 唯一分配、MVP 划分
│   │   ├── prd/                            # [包 57] PRD、需求细节、验收条件、MVP 交接
│   │   ├── architecture/                   # [包 58] ASD、FUNCTION 唯一提供方、中央规约生产
│   │   ├── design/                         # [包 59] DSD、中央规约只读消费、多 FUNCTION 绑定
│   │   ├── testing/                        # [包 60] TDD、策略、用例、追溯、覆盖盲区
│   │   └── decision/                       # [包 61] ADR、决策状态、审批、替代、CONTEXT 台账
│   └── platform/                           # 平台校验与分发（9 包；目标/未落地）
│       ├── validation/                     # 校验导航目录（3 包；目标/未落地）
│       │   ├── contracts/                  # [包 62] 检查器注册、场景、范围、退出码、报告契约
│       │   ├── engine/                     # [包 63] 检查器发现、调度、缺失/未完成语义
│       │   └── reporting/                  # [包 64] 报告汇总、失败优先、覆盖范围、离线比较
│       └── distribution/                   # 分发导航目录（6 包；目标/未落地）
│           ├── catalog/                    # [包 65] 可信来源、候选快照、精确制品、缓存、访问
│           ├── resolution/                 # [包 66] 根需求求解、约束图、精确锁、策略、差异解释
│           ├── installation/               # [包 67] 环境布局、文件归属、预览、事务、恢复、卸载
│           ├── upgrade/                    # [包 68] 兼容影响、迁移路径、检查点、升级、回滚
│           ├── publishing/                 # [包 69] 变化发现、版本、可复现构建、制品、组合、Tag
│           └── bootstrap/                  # [包 70] 最小启动资源、获取、Agent/知识库分阶段引导
├── skills/                                 # 34 个扁平技能包，独立发布与安装
│   ├── README.md                           # 现行技能清单与命令导航
│   ├── routing.md                          # 现行技能族、意图路由、协作协议分工
│   ├── agent-install/                       # [技能 1] agent-install 意图、授权与薄编排 
│   ├── agent-upgrade/                       # [技能 2] agent-upgrade 意图、授权与薄编排 〔目标/未落地〕
│   ├── agent-repair/                        # [技能 3] agent-repair 意图、授权与薄编排 〔目标/未落地〕
│   ├── agent-remove/                        # [技能 4] agent-remove 意图、授权与薄编排 〔目标/未落地〕
│   ├── agent-publish/                       # [技能 5] agent-publish 意图、授权与薄编排 
│   ├── kb-install/                          # [技能 6] kb-install 意图、授权与薄编排 〔目标/未落地〕
│   ├── kb-upgrade/                          # [技能 7] kb-upgrade 意图、授权与薄编排 〔目标/未落地〕
│   ├── kb-reset/                            # [技能 8] kb-reset 意图、授权与薄编排 〔目标/未落地〕
│   ├── kb-publish/                          # [技能 9] kb-publish 意图、授权与薄编排 〔目标/未落地〕
│   ├── kb-link/                             # [技能 10] kb-link 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-agent/                            # [技能 11] kn-agent 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-index/                            # [技能 12] kn-index 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-tag/                              # [技能 13] kn-tag 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-extract/                          # [技能 14] kn-extract 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-distill/                          # [技能 15] kn-distill 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-archive/                          # [技能 16] kn-archive 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-build/                            # [技能 17] kn-build 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-ontology/                         # [技能 18] kn-ontology 意图、授权与薄编排 〔目标/未落地〕
│   ├── kn-review/                           # [技能 19] kn-review 意图、授权与薄编排 〔目标/未落地〕
│   ├── doc-merge/                           # [技能 20] doc-merge 意图、授权与薄编排 〔目标/未落地〕
│   ├── doc-revise/                          # [技能 21] doc-revise 意图、授权与薄编排 〔目标/未落地〕
│   ├── doc-simplify/                        # [技能 22] doc-simplify 意图、授权与薄编排 〔目标/未落地〕
│   ├── doc-review/                          # [技能 23] doc-review 意图、授权与薄编排 〔目标/未落地〕
│   ├── sdx-domain-division/                 # [技能 24] sdx-domain-division 意图、授权与薄编排 〔目标/未落地〕
│   ├── sdx-solution/                        # [技能 25] sdx-solution 意图、授权与薄编排 
│   ├── sdx-analysis/                        # [技能 26] sdx-analysis 意图、授权与薄编排 
│   ├── sdx-feature/                         # [技能 27] sdx-feature 意图、授权与薄编排 
│   ├── sdx-prd/                             # [技能 28] sdx-prd 意图、授权与薄编排 
│   ├── sdx-architecture/                    # [技能 29] sdx-architecture 意图、授权与薄编排 〔目标/未落地〕
│   ├── sdx-function-spec/                   # [技能 30] sdx-function-spec 意图、授权与薄编排 〔目标/未落地〕
│   ├── sdx-design/                          # [技能 31] sdx-design 意图、授权与薄编排 
│   ├── sdx-test/                            # [技能 32] sdx-test 意图、授权与薄编排 
│   ├── sdx-decision/                        # [技能 33] sdx-decision 意图、授权与薄编排 〔目标/未落地〕
│   └── sdx-review/                          # [技能 34] sdx-review 意图、授权与薄编排 〔目标/未落地〕
└── dev/                                    # 仓库研发设施（不计发布单元）
    ├── testing/                            # 测试运行器、注册、断言、夹具与环境（目标/未落地）
    ├── evaluation/                         # 行为评测、证据、判分、校准、基线（目标/未落地）
    ├── integration/                        # 跨包、交接、隔离安装与兼容验证（目标/未落地）
    ├── migrations/                         # 仓库级一次性迁移登记与历史样本（目标/未落地）
    └── tooling/                            # 架构、清单、引用、资源、发行审计（目标/未落地）
```

### 目标包文件约定

- 每个独立模块包至少维护 `README.md`、`manifest.yaml` 与包内 `tests/`；按需设置 `contracts/`、`contracts/documents/`、`profiles/`、`examples/`、`interfaces/` 与 `src/`。
- 模块组 README 维护子包边界、依赖矩阵与协作关系；独立包 README 维护文件级结构、公开契约、使用方式、独立升级条件与验收。复杂能力目录另设 README。
- 现有已落地导航入口只能链接到现有文件；`agent/modules/README.md` 与未落地组 README 在任务 03 及后续任务完成前保持纯文本说明。

## 发布单元计数

目标总计 **104 个独立发布单元 = 70 个模块包 + 34 个技能包**。

### 模块包 70

| 领域 | 分组 | 数量 | 叶子包路径 |
| --- | --- | ---: | --- |
| Core | Foundation | 9 | `common/runtime`、`common/filesystem`、`common/logging`、`common/git`、`common/markdown`、`agent/workspace`、`agent/config`、`agent/resources`、`agent/cli` |
| Core | Engineering | 5 | `common`、`stacks/languages/java`、`stacks/frameworks/spring`、`stacks/middleware/dubbo`、`stacks/build-tools/maven` |
| Core | Development | 4 | `packaging`、`modules`、`skills`、`evaluation` |
| Core | Collaboration | 9 | `interaction/questioning`、`interaction/clarification`、`interaction/grilling`、`interaction/authorization`、`workflow/model`、`workflow/cycle`、`workflow/light-flow`、`session/todo`、`session/artifacts` |
| Core | Writing | 1 | `writing` |
| **Core 小计** |  | **28** |  |
| Knowledge | Ontology | 5 | `ontology/model`、`ontology/engine`、`ontology/storage`、`ontology/query`、`ontology/cli` |
| Knowledge | Instance | 4 | `instance/identity`、`instance/document`、`instance/exchange`、`instance/cli` |
| Knowledge | Federation | 1 | `federation` |
| Knowledge | Authoring | 10 | `authoring/governance`、`authoring/overview`、`authoring/handoff`、`production/extract`、`production/distill`、`production/archive`、`production/build`、`maintenance/merge`、`maintenance/revise`、`maintenance/tag` |
| Knowledge | Indexing | 3 | `indexing/scanning`、`indexing/navigation`、`indexing/blocks` |
| **Knowledge 小计** |  | **23** |  |
| SDX | 十个同级包 | 10 | `shared`、`domains`、`solution`、`analysis`、`feature`、`prd`、`architecture`、`design`、`testing`、`decision` |
| **SDX 小计** |  | **10** |  |
| Platform | Validation | 3 | `validation/contracts`、`validation/engine`、`validation/reporting` |
| Platform | Distribution | 6 | `distribution/catalog`、`distribution/resolution`、`distribution/installation`、`distribution/upgrade`、`distribution/publishing`、`distribution/bootstrap` |
| **Platform 小计** |  | **9** |  |
| **模块包合计** |  | **70** | Core 28 + Knowledge 23 + SDX 10 + Platform 9 |

70 个目标模块包的规范相对仓库根路径如下（可逐行复算）：

```text
agent/modules/core/foundation/common/runtime
agent/modules/core/foundation/common/filesystem
agent/modules/core/foundation/common/logging
agent/modules/core/foundation/common/git
agent/modules/core/foundation/common/markdown
agent/modules/core/foundation/agent/workspace
agent/modules/core/foundation/agent/config
agent/modules/core/foundation/agent/resources
agent/modules/core/foundation/agent/cli
agent/modules/core/engineering/common
agent/modules/core/engineering/stacks/languages/java
agent/modules/core/engineering/stacks/frameworks/spring
agent/modules/core/engineering/stacks/middleware/dubbo
agent/modules/core/engineering/stacks/build-tools/maven
agent/modules/core/development/packaging
agent/modules/core/development/modules
agent/modules/core/development/skills
agent/modules/core/development/evaluation
agent/modules/core/collaboration/interaction/questioning
agent/modules/core/collaboration/interaction/clarification
agent/modules/core/collaboration/interaction/grilling
agent/modules/core/collaboration/interaction/authorization
agent/modules/core/collaboration/workflow/model
agent/modules/core/collaboration/workflow/cycle
agent/modules/core/collaboration/workflow/light-flow
agent/modules/core/collaboration/session/todo
agent/modules/core/collaboration/session/artifacts
agent/modules/core/writing
agent/modules/knowledge/ontology/model
agent/modules/knowledge/ontology/engine
agent/modules/knowledge/ontology/storage
agent/modules/knowledge/ontology/query
agent/modules/knowledge/ontology/cli
agent/modules/knowledge/instance/identity
agent/modules/knowledge/instance/document
agent/modules/knowledge/instance/exchange
agent/modules/knowledge/instance/cli
agent/modules/knowledge/federation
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
agent/modules/knowledge/indexing/scanning
agent/modules/knowledge/indexing/navigation
agent/modules/knowledge/indexing/blocks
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
agent/modules/platform/validation/contracts
agent/modules/platform/validation/engine
agent/modules/platform/validation/reporting
agent/modules/platform/distribution/catalog
agent/modules/platform/distribution/resolution
agent/modules/platform/distribution/installation
agent/modules/platform/distribution/upgrade
agent/modules/platform/distribution/publishing
agent/modules/platform/distribution/bootstrap
```

### 技能包 34

| 命令族 | 数量 | 技能目录 |
| --- | ---: | --- |
| Agent 环境与发行 | 5 | `agent-install`、`agent-upgrade`、`agent-repair`、`agent-remove`、`agent-publish` |
| 知识库管理 | 5 | `kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish`、`kb-link` |
| 知识内容与导航 | 9 | `kn-agent`、`kn-index`、`kn-tag`、`kn-extract`、`kn-distill`、`kn-archive`、`kn-build`、`kn-ontology`、`kn-review` |
| 通用文档 | 4 | `doc-merge`、`doc-revise`、`doc-simplify`、`doc-review` |
| SDX 规约驱动交付 | 11 | `sdx-domain-division`、`sdx-solution`、`sdx-analysis`、`sdx-feature`、`sdx-prd`、`sdx-architecture`、`sdx-function-spec`、`sdx-design`、`sdx-test`、`sdx-decision`、`sdx-review` |
| **技能合计** | **34** |  |

### 不计数对象与复算口径

- **导航目录**：`modules/`、`modules/README.md`（目标）、`modules/core/`、`modules/knowledge/`、`modules/platform/`、`modules/sdx/`、`foundation/`、`foundation/common/`、`foundation/agent/`、`engineering/`、`engineering/stacks/`、`development/`、`collaboration/`、`interaction/`、`workflow/`、`session/`、`writing/`、`knowledge/ontology/`、`knowledge/instance/`、`knowledge/authoring/`、`knowledge/authoring/authoring/`、`knowledge/authoring/production/`、`knowledge/authoring/maintenance/`、`knowledge/indexing/`、`sdx/`、`platform/validation/`、`platform/distribution/` 均不单独计数。
- **`dev/`**：`testing/`、`evaluation/`、`integration/`、`migrations/`、`tooling/` 是本仓研发设施，不计产品发布单元，也不得成为正式运行依赖。
- **发行组合**：Profile、`releases/` 记录、组合级锁与验收记录是发行编排结果，不另计包。
- **引导资源集合**：根 `bootstrap.sh`、预锁定最小运行资源与引导清单是交付/启动资源，不另计包。
- **缓存与临时产物**：缓存、运行数据、日志和可重建临时结果不发布，不形成发布单元。
- **复算**：Core 28（9+5+4+9+1）+ Knowledge 23（5+4+1+10+3）+ SDX 10 + Platform 9（3+6）= 70；技能 5+5+9+4+11 = 34；70 + 34 = **104**。

## 领域职责与依赖矩阵

### Core 28

| 分组 | 包级职责 | 依赖与边界 |
| --- | --- | --- |
| Foundation 9 | `common/runtime`（环境/进程）、`filesystem`（路径/文件/摘要/备份/原子替换/文件锁）、`logging`（日志/输出流）、`git`（仓库操作）、`markdown`（语法结构/有效正文/章节边界）；`agent/workspace`（工作区发现/上下文）、`config`（配置/公共结构校验）、`resources`（公开资源定位）、`cli`（命令契约/发现/路由/帮助/兼容） | 通用基础 `common` 可脱离 Agent 使用，内部仅 `git → runtime`；`workspace`、`config`、`resources` 均依赖 `filesystem`，`workspace` 另依赖 `config`；统一 CLI 按声明发现已安装命令并检查重名，不静态依赖全部提供方，领域保留专属命令、参数与退出码；通用基础不得反向依赖 Agent 基础；Foundation 不解析联邦清单，也不反向依赖 Federation；`filesystem` 为 Federation 提供文件摘要、备份、原子替换和本机锁，`markdown` 为 Indexing 提供正文区域与章节边界解析 |
| Engineering 5 | `common` 维护通用工程原则、架构与 DDD/六边形、设计、编码、构建、测试与 Git 审批；`stacks/languages/java`、`frameworks/spring`、`middleware/dubbo`、`build-tools/maven` 分别维护技术栈规则、模板与检测 | `java`、`maven` 依赖 `common`；`spring`、`dubbo` 依赖 `java`；Dubbo 按需依赖 Spring；Maven 按需依赖 Java 或 Spring；直接使用 Common 时显式声明；技术版本与包版本分离；不设 Engineering 统一 CLI，校验由 `platform/validation` 调度 |
| Development 4 | `packaging` 定义清单、身份、版本、运行/研发依赖、能力、导出与派生产物；`modules` 约束模块布局、边界、接口与脚手架；`skills` 约束 Skill 最小结构、布局、路由与编排；`evaluation` 独立定义行为评测模型、断言、证据、判分与校准 | `modules`、`skills` 依赖 `packaging`；`evaluation` 独立于 Skills；明确运行与研发依赖、必选与按能力启用；运行引用与研发引用分别核验依赖与可达性，说明链接只查可达性，示例路径显式标识；`packaging` 定义通用约束，类型专属规则就近维护，`dev/tooling` 执行源码审计并报告未覆盖项 |
| Collaboration 9 | `questioning` 提供逐问与分轮批量策略；`clarification`（意图澄清）与 `grilling`（决策挑战与收敛）依赖 `questioning`；`authorization` 独立定义授权范围、复用、失效与撤回；`workflow/model` 定义状态、动作、转换、Profile 公共结构；`workflow/cycle` 依赖 `model`、`authorization`、`clarification`、`grilling`；`workflow/light-flow` 依赖 `model`、`authorization`；`session/todo` 管理开放待办生命周期；`session/artifacts` 管理会话材料隔离与校验 | 领域提供 Profile 和检查条件，Skill 绑定动作与风险；暂停/恢复归所属流程；纯协议模块无需 Foundation 运行时；`artifacts` 按需使用 `foundation/common/filesystem`；Collaboration 不解析知识交接字段，不替代 Handoff 的开放任务适配 |
| Writing 1 | 单包维护文档 A/B/C 分类、受众、结构、语言、精简、一致性、入口文档体例、Profile 组合与质量校验；`formats/markdown` 复用 Foundation Markdown 解析 | 可配置项按默认、领域、Skill、本次要求逐层组合，无工程配置层；风格配置不得覆盖事实、强制结构与验收约束；语义审查与机器校验分开，推进与授权归 Collaboration；正式模板与分析规则归领域模块，不复制到 Skill |

### Knowledge 23

| 分组 | 包级职责 | 依赖与边界 |
| --- | --- | --- |
| Ontology 5 | `model` 定义通用元本体、知识库元本体、领域扩展与标准实体/批次/图契约；`engine` 组合模型、校验扩展属性/关系、构建图、推理、溯源与流水线；`storage` 分离读写接口与 SQLite 图/全文存储（含正文 FTS）；`query` 提供实体、遍历、检索、统计、溯源、只读查询；`cli` 提供标准实体输入命令与可选依赖检查 | 模型按命名空间增量合并，核对 ID、版本与 SHA-256，拒绝覆盖与循环；`engine` 只依赖 `model` 公开契约，先校验断言图再推理、记录来源并复核闭包；`storage` 依赖 `model`；`query` 依赖 `model` 与 `storage` 只读接口，不依赖 Engine；`cli` 按命令编排公开能力，可脱离 Skill；标准批次消费 Federation 已解析引用、来源与未解析项，图构建器不得另行解析联邦清单；校验无需 Storage，查询无需 Engine |
| Instance 4 | `identity` 依据模型规则构造、解析、核验限定身份与宿主链；`document` 分离逻辑实体、文档表达与原文快照，维护 OKF/Markdown、Profile、布局、局部无损读写；`exchange` 导出含来源、关系、模型摘要与覆盖范围的标准批次；`cli` 汇集身份、文档、批次命令 | `identity` 与 `document` 依赖 `model` 公开契约；`exchange` 复用 `document` 逻辑字段；`cli` 通过三个核心包公开接口执行；实例核心可脱离 CLI 与 Ontology Engine、Storage、Query 使用；Instance 不反向依赖 Federation，向 Federation 公开身份解析与文档实体定位/预览/单文件无损写入接口；按已核实宿主链消歧，不从路径推断归属 |
| Federation 1 | 单包维护联邦模型、Profile、清单、拓扑、解析、引用、槽位、操作、校验与 CLI：稳定库身份、层级、双边治理归属、单边消费登记、按消费库与实体完整身份判重、跨库写计划/锁/恢复 | 默认离线；归属登记形成无环森林，消费单边登记不改归属、不建槽位、不参与上行蒸馏；允许合法消费环路并防重复遍历；消费 Instance 公开契约核实实际身份与定位；仅引用有效记录，不静默覆盖；默认只读解析与计划，跨库写入按序加锁、逐项记录恢复依据、部分失败停写并复验后清理；公开 Python API 与包内 CLI，校验器只读且不反向调用写入 |
| Authoring 10 | 公共包：`authoring/governance`（来源、候选事实、冲突、核验、Profile）、`authoring/overview`（三列表/增量/生命周期/模板）、`authoring/handoff`（最小变更计划/检查点/快照/恢复）；生产包：`production/extract`、`production/distill`、`production/archive`、`production/build`；维护包：`maintenance/merge`、`maintenance/revise`、`maintenance/tag` | 候选事实保留来源与范围，处理 HARD/SEMANTIC/POSSIBLE 冲突；事实变更须 PASS 与有效授权，CONFLICT/UNVERIFIED 阻断，非事实修正须以差异证明 NOT_APPLICABLE；变更先登记 Handoff 待办与计划，写前复核基线、授权与治理；归档先写章节并验收，再结清对应 overview 要点，构建失败保留章节与开放交接；构建可读取已归档章节并重试；摘录持久决策须核验 Decision 有效结论，业务正文不直链 ADR；各阶段按公开产物交接，Skill 只做语义判断、交互授权与薄编排；不建永久证据库或独立 EVID 文件，不向实体正文/元数据添加流程状态 |
| Indexing 3 | `scanning` 维护扫描范围、覆盖缺口与增量基线；`navigation` 维护导航贡献契约、模板渲染与完整验收；`blocks` 独立核验标记、归属、章节边界并局部更新受管区块 | `blocks` 仅依赖 Foundation Markdown/Filesystem，默认 Python API 调用；保护人工正文、围栏代码、锚点与换行，禁止区块交叉、嵌套与跨段；读取、预览与执行分离，旧标记只读兼容、迁移/修复显式；局部成功不推进未完成范围，Build 单独更新实体块不推进扫描基线；完整范围收尾复核后才推进扫描基线，局部导航更新不得代替全量验收；同名多实例须显式标识，受管区块与人工正文边界可验证 |

### SDX 10

| 包 | 拥有职责 | 边界与交接 |
| --- | --- | --- |
| `shared` | IDEA-ID、阶段身份与路径、产物注册、生命周期、基线、追溯、交接与场景适配 | 产物只维护直接引用，由此派生覆盖与反向影响；区分会话确认、正式审批与基线有效性；旧格式只读，迁移显式；各 SDX 技能共用公开契约 |
| `domains` | 候选领域划分、正式业务实体总图与分域关系 | 证据充分后才绑定正式业务实体；候选领域与正式实体分开管理，缺口单列 |
| `solution` | 独立系列、完整方案版本、前版保留、跨系统承接 | 区分草稿与生效版本；一个方案可承接多条 Analysis 需求链 |
| `analysis` | 需求分析、问题、目标、场景、范围、里程碑 | 承接 Solution 方案与 Shared 身份；向 Feature 提供范围来源、候选功能与追溯依据 |
| `feature` | 特性分解、FR、MVP 划分、延期/排除项与硬依赖 | 每个已承诺 FR 唯一分配到一个 MVP；说明规则、依赖、延期、排除与硬依赖；向 PRD 提供同一需求身份 |
| `prd` | 所选 MVP 的 PRD、需求细节、用例、用户故事、验收条件 | 继承 FR、BR、NFR；分别向 Architecture、Design、Testing 提供 MVP 验收投影；未承诺项不得混入正式交付范围 |
| `architecture` | ASD、FUNCTION 唯一提供方、参与者、消费者、外部契约、中央规约生产 | **每份正式 ASD 至少包含一份 FUNCTION，单服务同样适用**；FUNCTION 明确唯一提供方、参与者、消费者及外部契约；ASD 不能替代 FUNCTION；中央规约由本包定义并对外公开 |
| `design` | 应用级 DSD、中央规约只读消费、实现细节、多 FUNCTION 绑定 | DSD 可绑定多份已核实 FUNCTION，逐份核验身份、归属与摘要；缺少 FUNCTION 时仅可分析，不能交付正式 DSD；不得改写中央规约 |
| `testing` | TDD、测试策略、用例、数据、环境、追溯与覆盖盲区 | 区分设计覆盖率、执行率与通过率；缺失 DSD 时如实报告盲区；用例关联 PRD 验收条件并回溯 Architecture/Design；验证行为与追溯一致性 |
| `decision` | ADR 正文权威、CONTEXT 派生分类/编号/要点/状态/范围/来源/替代关系/ADR 链接、决策审批与适用性查询 | ADR 正文为权威；显式预览差异与重建；重号、解析失败或扫描不全禁止覆盖；仅阻断依赖未决、冲突、失效、占位或无法核实的决策交接；替代关系不得成环；复用 Shared 分析影响并按需投影到 Ontology |

### Platform 9

| 分组 | 包级职责 | 依赖与边界 |
| --- | --- | --- |
| Validation 3 | `contracts` 定义命令、参数、结果 Schema、检查器公开注册协议、场景/范围、退出码与报告契约；`engine` 发现并调度已安装检查器、核对必需检查；`reporting` 汇总逐项状态、失败、缺项、覆盖范围与离线比较 | 统一校验退出码固定为 `0` 通过、`1` 失败、`2` 未完成；失败与缺项并存返回 `1`，报告保留两者；缺必需项的报告指出检查项与原因；影响结论的不可读依赖计未完成，范围外覆盖缺口单列；退出码 `1`、`2` 均阻断；`validate` 全程只读且仅加载校验所需资源，不执行原有写入参数；`generate`/`build` 的显式写入由对应命令授权；Validation 发现领域检查器，不替代领域事实核验，不反向依赖领域写入 |
| Distribution 6 | `catalog`（来源/候选快照/精确制品/缓存/访问/信任）、`resolution`（根需求求解/约束图/精确锁/策略/差异解释）、`installation`（环境布局/文件归属/预览/事务/恢复/卸载）、`upgrade`（兼容评估/迁移路径/检查点/升级/回滚）、`publishing`（变化发现/版本/可复现构建/制品/组合/Tag）、`bootstrap`（最小启动资源/获取/分阶段引导）；六包共享发布生命周期与依赖矩阵 | 共用 Development Packaging 身份/清单/能力/版本契约与 Foundation 环境/文件/摘要/Git/资源定位能力；运行与研发依赖分开求解，单环境每包仅激活一个版本；预览与执行共用精确计划，失配在写入前阻断，零写入预览；按锁复现失配不写；选择性升级优先保持无关版本；文件、入口、配置、锁与归属同受管事务恢复；保护未受管与本地修改，卸载保留共享依赖；第三方技能三方比较，外部失败停写、保留现场，不自动重试/换源/回滚；知识库先分批验收再推进版本；Bootstrap 先 Agent 后知识库，知识库失败保留成功 Agent，重试前核对身份与组合后只接续失败阶段 |

## 技能编排与跨模块交接

技能目录保持扁平：完整命令清单唯一维护在 [技能清单](skills/README.md)，技能族、意图路由与协作协议唯一维护在 [共享工作流路由](skills/routing.md)。下表使用 34 个目标技能名；〔目标/未落地〕的名称只作设计说明，不对应当前可点击目录，现行命令仍按当前实现运行。Skill 只负责参数、交互、授权与薄编排；正式模板、分析方法与业务规则归领域模块，不复制到 Skill。

### 技能与主要消费模块

| 技能 | 主要消费模块 / 公开能力 |
| --- | --- |
| `kn-agent`、`doc-simplify` | `core/writing`、`core/foundation` 的公开入口 |
| `kn-extract`、`kn-archive`、`doc-merge`、`doc-revise`、`kn-tag` | `knowledge/authoring` 对应生产/维护包 |
| `kn-distill` | `knowledge/authoring/production/distill`、`knowledge/federation` |
| `kn-build` | `knowledge/authoring/production/build`、`knowledge/instance`、`knowledge/indexing` |
| `kn-index` | `knowledge/indexing/scanning`、`knowledge/indexing/navigation`、`knowledge/indexing/blocks` |
| `kn-ontology` | `knowledge/ontology/{model,engine,storage,query,cli}` 与 `knowledge/federation` 公开契约 |
| `kb-link` | `knowledge/federation`、`knowledge/instance`、`platform/validation` |
| `agent-install`、`agent-upgrade`、`agent-repair`、`agent-remove`、`agent-publish` | `platform/distribution`：安装、升级、修复、卸载与组合发行分别编排 |
| `agent-upgrade` 的第三方来源策略 | `platform/distribution/upgrade`：与第三方技能升级按来源分别计划与授权 |
| `kb-install`、`kb-upgrade`、`kb-reset`、`kb-publish` | `platform/distribution`（知识库初始化、升级、发布）及所选内容对应的领域模块 |
| `sdx-domain-division`、`sdx-solution`、`sdx-analysis`、`sdx-feature`、`sdx-prd`、`sdx-architecture`、`sdx-function-spec`、`sdx-design`、`sdx-test`、`sdx-decision`、`sdx-review` | `modules/sdx/*` 对应阶段契约与 `platform/validation` 公开校验；Shared 提供身份/路径/追溯，Decision 按阶段查询有效结论 |

每个可发布 Skill 必含 `SKILL.md` 与 `manifest.yaml`，声明直接依赖、必要能力与契约范围，并独立发版。`agents/` 只放平台适配；`references/` 按需提供 README、workflow、gates、parameters、quality-checklist、anti-patterns、gotchas，复杂交接另设 `handoff.md`；`assets/` 仅放交互示例与提示材料；`scripts/` 限参数转换、平台适配与薄编排；`tests/` 放确定性编排回归；`evals/` 放专属行为评测用例、判分、失败分析与校准。跨 Skill 仅按意图、上下文和交付物契约交接，共用流程引用 Collaboration，不复制领域实现。

### 关键交接与恢复

- **知识变更链**：`kn-extract`（提取）→ `kn-distill`（蒸馏）→ `kn-archive`（归档）→ `kn-build`（实体构建）→ `kn-index`（导航更新）；`doc-merge`、`doc-revise`、`kn-tag` 按维护意图独立进入。每个阶段按公开产物交接，不串联调用下一阶段。
- **事实与治理**：写入前核对来源、候选事实、冲突与授权；PASS 且授权有效才写事实；HARD/SEMANTIC/POSSIBLE 冲突、UNVERIFIED、未闭合冲突阻断或交领域裁决；非事实修正须有差异证明 NOT_APPLICABLE。
- **归档与构建接续**：归档产物为章节；章节验收通过后结清对应 overview 要点。若之后实体构建失败，只重试构建，不重复写已验收章节；构建可读取明确选定的已归档章节；实体及受影响引用验收后关闭交接待办。
- **联邦与链接**：`kb-link` 先读取实际身份与基线、生成预览和授权，再执行建联、换父、注销、消费登记、槽位修复与链接改写；跨库部分失败立即停止并保留恢复记录，接续前核对已写产物、保护后续编辑，允许显式回滚；校验器只读，不能反向调用写入。
- **导航与区块**：`kn-index` 分开扫描范围、导航贡献与受管区块；只更新声明的受管区域，保护人工正文、代码示例与锚点；完整范围收尾复核后才推进扫描基线，局部成功不推进未完成范围；Build 单独更新实体区块不推进扫描基线。
- **SDX 交付链**：Domains → Solution → Analysis → Feature → PRD → Architecture（ASD 必须含至少一份 FUNCTION）→ Design（可绑定多份 FUNCTION）与 Testing（TDD）；Decision 提供 ADR 权威与适用性查询，Shared 统一身份、路径与追溯。上游变更只重评受影响下游产物。
- **校验与发行**：Validation 发现并汇总领域检查器；Distribution 的 Resolution/Installation/Upgrade 复用公开计划与事务；Publishing 只发行有效变化包；Bootstrap 先完成 Agent 再初始化知识库。

## 版本、安装与发行

### 身份、版本与发布单元

- 每个包的身份由 `kind + name` 组成，发布版本由 `version` 标识；模块 `name` 为相对 `modules/` 的完整路径，Skill `name` 为命令名。格式代际与包版本分离；Schema `2.0.0` 与实例 Profile `ai-knowledge/v2` 保持兼容识别。
- 发布号采用 `yyyy.MM.dd.N`，`N` 从 1 递增；按年、月、日和流水号数值比较，禁止按字符串排序。SDX 十个阶段分别独立发布，不再共用单一发布版本。
- `publishing` 只发行有效变化的包；消费者仅因自身变化重新发行。正式构建固定已提交源码、版本、清单与制品 SHA-256；正式版本不可覆盖，废弃、撤回与替代单独记录。
- Tag 按模块、技能、组合命名空间区分；`releases/` 记录单包制品、组合精确锁、制品摘要与验收范围。复用已有验收证据必须匹配版本、摘要、能力与环境。

### 依赖解析与安装

- 安装先读取所选包清单，计算直接与传递依赖，合并版本区间、平台与能力约束，检查冲突与循环，再生成精确 `manifest.lock` 与文件级安装计划。
- 安装计划固定各包精确版本、制品来源、目标路径、归属与运行包摘要；执行复用已预览计划。按锁安装失配在写入前失败；显式更新才重新求解并预览，并校验受影响消费者。
- 同一 Agent 安装目标内，包文件、`manifest.lock`、安装归属记录与平台发现入口作为同一受管事务生效。可捕获失败时整批恢复并复验入口与链接；断电或强制终止保留现场，由操作者核对备份后显式恢复。联邦跨仓写入保留逐仓恢复记录。
- 源码树与安装树中的 `modules/`、`skills/` 同构；运行资源与研发资源分开声明，缓存和临时结果不发布；安装闭包不得引入未声明的 `dev/` 研发材料。运行引用与研发引用分别核验依赖与可达性，说明链接仅查可达性，示例路径显式标识。
- 安装支持位置、平台、工作区、组件选择与预览参数。预设组合包括 `minimal`、`engineering`、`knowledge`、`ontology`、`sdx`、`development`、`full`，并允许按需选择包与能力；组合是需求输入和验收记录，不是新的发布单元。

### 升级、发布与 Bootstrap

- 选择性升级优先保持无关版本，只调整指定包及必要依赖；升级前评估受影响消费者、兼容区间与迁移路径。需要数据迁移时由领域提供转换与验收，Distribution 协调事务与阶段检查点。
- 知识库按发布快照独立选版，支持全量对齐或基于可信版本增量升级，同版仅全量；正文与联邦身份受保护，纯结构变更须有差异证明，事实和关系变化交领域治理裁决；分批验收通过后才推进版本。
- 第三方技能依据来源、链接与锁识别归属；采用旧上游、本地、新上游三方比较，合并仅作候选；外部工具失败后停止写入并保留现场，不自动重试、换源或回滚。
- `agent-publish` 仅发布已验证组合；指定组合时 `agent-install` 按锁复现；按需重新求解时只有精确版本与摘要均匹配才继承组合验收记录。
- Bootstrap 通过最小启动入口取得预锁定运行资源，正式求解与安装复用公开能力；支持本地、离线与获准远程来源。Agent 阶段失败阻断知识库阶段；知识库初始化失败保留已成功的 Agent 安装，重试前核对身份与组合后只接续失败阶段。

## 架构验收

### 验收场景

| 验收面 | 通过条件 |
| --- | --- |
| 范围与结构 | 架构图位于逐项注释目录树之前；图例明确区分运行依赖、研发依赖、动态能力调用与交付物消费，并写明箭头方向；正文只写最终目标设计，不伪造已落地入口；未落地路径仅用文本说明 |
| 数量可复算 | 逐组枚举得到 Core 28（Foundation 9 + Engineering 5 + Development 4 + Collaboration 9 + Writing 1）、Knowledge 23（Ontology 5 + Instance 4 + Federation 1 + Authoring 10 + Indexing 3）、SDX 10、Platform 9（Validation 3 + Distribution 6），技能 34（Agent 环境与发行 5 + 知识库管理 5 + 知识内容与导航 9 + 通用文档 4 + SDX 规约驱动交付 11），模块 70 + 技能 34 = 104；导航目录、`dev/`、发行组合和引导资源不计数 |
| 模块边界与依赖 | 所有包只消费公开契约与公开资源；实际调用声明直接依赖；模块不依赖 Skill；Skill 不跨包访问私有实现或复制领域实现；生产代码不依赖 `dev/`；运行依赖无环；仅研发依赖不进入正式运行闭包；静态声明、启用能力闭包及安装组合分别检查运行依赖环 |
| 动态发现与独立安装 | CLI/校验入口通过公开注册协议发现已安装能力，缺少能力明确报告；消费标准交付物无需安装生成方，使用解析实现时仍声明依赖；可分别验证实例读写、图谱查询、单个 SDX 技能及组合安装，源码树和安装树均能定位公开资源 |
| 模型与身份一致性 | 隔离安装中各运行消费者加载同一所选模型，核对加载路径、版本与摘要；覆盖治理、关系与身份加载、Profile、引擎及领域 Schema 初始化；扩展属性与关系随标准实体进入校验、构建、查询与溯源；身份消歧基于宿主链，不依赖路径 |
| 安装与发行 | 按锁复现已验证组合；失配在写入前失败；验证可捕获失败的整批恢复、备份人工恢复、选择性升级保留无关版本、卸载保留共享依赖、Bootstrap 知识库阶段失败后保留 Agent 并接续；第三方技能外部委托失败停写并保留现场 |
| 知识交接与恢复 | 验证按章节独立归档与构建、事实冲突裁决、章节验收后仅重试实体构建、待同步字段读取、发布门禁、实体及受影响引用验收后关闭待办；局部导航更新不推进完整扫描基线，索引明确报告未覆盖范围 |
| SDX 交付 | 覆盖候选领域到正式实体、一个方案多条需求链、FR 唯一 MVP、PRD 到 ASD/DSD/TDD 交接、单服务缺 FUNCTION 阻断、多份 FUNCTION 绑定、规约漂移、决策替代与下游重评 |
| 校验与发布 | 统一校验退出码 `0` 通过、`1` 失败、`2` 未完成；失败与缺项并存返回 `1` 且报告保留两者；必需检查缺失不通过；影响结论的不可读依赖未完成；范围外缺口单列；`validate` 全程只读；`publishing` 仅发行变化包并固定提交与摘要 |
| 内容与导航可达性 | 业务实体 ID、跨库引用、需求产物路径、受管导航区块、增量锚点与评测用例 ID 有效；全部正式文档链接与锚点可达；未落地目录与 README 不以可点击链接出现；`agent/modules/README.md` 由任务 03 落地后再补链接 |

### 文档走查结论（2026-12-18）

- 本文件已统一目标口径为 **104 = 70 个模块包 + 34 个技能包**：Core 28（9+5+4+9+1）、Knowledge 23（5+4+1+10+3）、SDX 10、Platform 9（3+6）、Skills 34（5+5+9+4+11）；70 个模块包路径在计数节逐条列出，可逐行复算。
- 架构图位于目录树之前，图例明确四种关系及箭头方向；目录树逐项注释职责；可点击链接仅指向当前存在的文件。
- `agent/modules/README.md` 与各目标包 README 已作为设计文档落盘；未迁移/新建模块运行实现、清单、锁、Tag 或制品。

### 未覆盖项

- 仅交付最终总体目标设计与文档走查证据；不迁移或改造源码、脚本、技能、测试与历史交付物。
- 目标模块目录与包级/组级 README 已作为设计文档交付；运行实现、实际 `manifest.yaml`、锁、发行组合与运行时测试未迁移，留待后续源码实施。
- 未生成清单、锁、发行组合、制品或 Tag；未验证实际隔离安装、升级、恢复与行为评测。
- 运行依赖无环、静态声明/启用能力闭包/安装组合检查、行为评测门禁与多平台运行验证尚未执行，须在后续源码实施阶段验证；确定性测试与设计走查不能替代未执行的行为评测。
