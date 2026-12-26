# Engineering 工程约束导航

> **定位**：本页是 Core / Engineering（6 个独立发布包）的目标态入口，面向工程负责人、规范作者与规则校验维护者。

本组共 **6 个独立发布单元**：`common`、`sdd`、`stacks/languages/java`、`stacks/frameworks/spring`、`stacks/middleware/dubbo`、`stacks/build-tools/maven`。`engineering/`、`stacks/` 及 `languages/`、`frameworks/`、`middleware/`、`build-tools/` 仅作导航目录，不计数、不独立发布。总体架构与 110 个发布单元计数见[Agent 模块化架构设计](../../../DESIGN.md)，入口写作体例见 [Markdown 文档规范](../writing/contracts/documents/markdown.md) 与 [协作门禁](../collaboration/contracts/gates.md)。

## 叶子包导航

| 包 | 职责边界 | 目标 README |
| --- | --- | --- |
| Common（`common/`） | 通用架构、DDD 建模、分层与六边形架构；组件/接口/数据设计；编码、构建、测试与 Git 审批规则；Profile 规则、阈值与冲突处理；不维护技术栈模板 | [Common 包](common/README.md) |
| SDD（`sdd/`） | 可选模块，公开工作空间、工单、执行和验收契约，提供规格、工单、验收模板和工具。无用户命令，见[安装组合](../../../README.md#sdd-安装组合) | [SDD 包](sdd/README.md) |
| Java（`stacks/languages/java/`） | Java 语言与版本规则、架构到包结构的映射、Java 模板与只读检查；不代替 Spring、Dubbo 或 Maven 规则 | [Java 包](stacks/languages/java/README.md) |
| Spring（`stacks/frameworks/spring/`） | Spring 框架用法、版本差异、模板与只读检查；不定义 Dubbo 集成或 Maven 构建插件 | [Spring 包](stacks/frameworks/spring/README.md) |
| Dubbo（`stacks/middleware/dubbo/`） | Dubbo RPC 与 Spring 集成规则、版本差异、模板与只读检查；按需启用 Spring 集成 | [Dubbo 包](stacks/middleware/dubbo/README.md) |
| Maven（`stacks/build-tools/maven/`） | Maven 编译、打包、父 POM、依赖管理与可复现构建规则、模板与只读检查；按需对接 Java 或 Spring | [Maven 包](stacks/build-tools/maven/README.md) |

## 职责与领域边界

| 责任 | 唯一维护方 | Engineering 的边界 |
| --- | --- | --- |
| Git 仓库操作、远端、对象与命令执行 | Foundation 的 `common/git` | 不实现 Git 操作，不在 Engineering 包内复制底层的 fetch/push/暂存行为 |
| Git 审批规则、提交/分支/评审要求 | Engineering 的 `common/contracts/git/` | 只定义需要审批的动作、证据与门禁，不代替实际 Git 操作，也不判断授权是否有效 |
| 授权范围、复用、失效与撤回 | Collaboration 的 `interaction/authorization` | 消费其公开授权有效性结论；规则配置不能扩大、复用或覆盖授权范围 |
| 正式发布标题与发布标签 | Distribution 的 `publishing` | 不定义正式发行标记、标签格式或制品发布流程 |
| 通用工程原则与规范 | Engineering 的 `common/contracts/` | 可脱离 Agent 安装独立使用；不复制知识领域 KP，也不承载 SDX 阶段产物 |
| Agent 包开发规范 | Development 的 `packaging`、`modules`、`skills` | 不维护包清单、模块布局、Skill 布局或开发脚手架规范 |
| SDX 阶段产物与追溯 | SDX 的 `shared` 及各阶段包 | 不在通用工程规范中维护需求、方案、ASD/DSD/TDS 或决策台账 |

当前工作树中的 [CONVENTIONS.md](contracts/CONVENTIONS.md)、[architecture.md](contracts/architecture.md)、[java-guidelines.md](contracts/coding/java-guidelines.md)、[maven-guidelines.md](contracts/coding/maven-guidelines.md)、[project-structure.md](contracts/coding/project-structure.md)、[design-guidelines.md](contracts/design/design-guidelines.md)、[testing-guidelines.md](contracts/testing/testing-guidelines.md) 与 [git.md](contracts/git.md) 是现行落地规则，仅作为迁移前参照；目标态由本组 6 个包接管其职责，混合的跨域导航与索引归 Agent 和模块总入口维护。

## 依赖矩阵

箭头从消费方指向提供方；`必需` 必须写入包清单，`按需` 仅在实际启用对应能力时声明，`直用声明` 表示直接调用 Common 公开契约或资源时必须显式声明。未实际调用的包不得加入依赖闭包。

| 消费方 \ 提供方 | Common | Java | Spring | Dubbo | Maven |
| --- | --- | --- | --- | --- | --- |
| **Common** | — |  |  |  |  |
| **Java** | 必需 | — |  |  |  |
| **Spring** | 直用声明 | 必需 | — |  |  |
| **Dubbo** | 直用声明 | 必需 | 按需（Spring 集成） | — |  |
| **Maven** | 必需 | 按需 | 按需 |  | — |

- **单向与无环**：固定边与所有可选组合均须无环；`Common` 不得依赖 Java/Spring/Dubbo/Maven，`Java` 不得依赖 Spring/Dubbo/Maven，`Spring` 不得依赖 Dubbo/Maven，`Dubbo` 不得依赖 Maven。Dubbo 启用 Spring 时形成 `Dubbo → Spring → Java → Common`，仍为单向链。
- **直接依赖完整**：安装或加载某包时，只展开其清单声明的直接依赖及必需传递依赖。Spring/Dubbo 直接调用 Common 时必须同时声明 Common，不能借 Java 的传递依赖隐式使用。
- **版本分层**：包发行版本、清单格式、公开契约、Profile Schema 与各技术版本分别管理。技术版本放在对应包的 `versions/<tech-version>/`，不能用包版本代替 Java、Spring、Dubbo 或 Maven 的技术版本，也不能以日期相近推断兼容。
- **独立发布条件**：每个叶子包各自维护清单、版本、回归测试和升级路径；公共规范可供普通工程脱离 Agent 使用。Engineering 不另设统一 CLI，只读校验器由 `platform/validation` 按公开注册协议调度。

## Profile 组合、合并与冲突处置

`common` 定义选层、阈值与冲突处理规则，Profile 只选择规则和可调阈值，不重新定义事实、架构原则或审批门禁。合并按 **默认（Common）→ 技术栈（Java/Spring/Dubbo/Maven）→ 目标工程** 逐层进行；同一字段按优先级覆盖，非可覆盖字段保留原值并校验约束。

以 Java + Spring 组合为例：

| 配置项 | 默认（Common） | 技术栈（Java） | 技术栈（Spring） | 目标工程覆盖 | 合并结果与冲突处置 |
| --- | --- | --- | --- | --- | --- |
| 提交/推送/合并审批 | 必须满足 Engineering 审批规则 | 继承 | 继承 | 不得关闭审批或伪造批准证据 | 强制审批始终生效；工程配置写 `skip_approval: true` 直接判无效，不能进入合并结果 |
| Java 语言底线 | 只定义可配置规则 | Java 17+ | 继承并约束框架所需语言范围 | 可提高到 21，不能低于 17 | 取 21；若写 11，报告 `java_baseline_conflict`，阻断并要求修正或架构裁决 |
| Spring 框架基线 | 不定义具体框架版本 | 继承 | Spring Boot 2.7.10+ | 可提高或保持，不能降低 | 降低时报告 `spring_baseline_conflict`；不得静默覆盖 |
| 测试与质量阈值 | 定义可调范围与下限 | 可收紧 Java 专属阈值 | 可补充框架集成阈值 | 只能在允许范围内调整 | 更严格值生效；超出范围或与栈约束冲突时保留各方来源并阻断 |
| 可选的 Dubbo/Maven 规则 | 不出现在默认闭包 | 不启用 | 不启用 | 仅在实际选择时加入 | 未启用不安装、不校验；启用后按各自清单加入对应直接依赖并重新检查无环 |

合并输出必须包含生效值、来源层与版本、被覆盖值及冲突诊断。遇到未知字段、Schema/契约版本不支持、阈值越界、必需审批被移除或冲突无法由规则裁决时，停止并报告，不把配置当成批准，也不自动选择任意一方。Profile 合并全程只读，不写目标文件。

## 交接与独立升级验收

| 验收面 | 通过条件 |
| --- | --- |
| 独立发布包 | 6 个叶子包各自存在 README、清单、版本、公开契约和包内回归；导航目录不计数。 |
| 依赖闭包 | 分别验证仅 Common、Common+Java、Common+Java+Spring、Common+Java+Dubbo、Common+Java+Spring+Dubbo、Common+Maven、Common+Java+Maven、Common+Java+Spring+Maven 组合；直接依赖与启用能力闭包均无环。 |
| Profile 与审批 | Java + Spring 示例可复算默认→技术栈→工程合并；审批不能被任何配置覆盖；冲突带来源阻断。 |
| 原则归属 | MP/AP、DDD、分层与六边形归 `common/contracts/architecture`；KP 归知识领域；SDX 阶段产物与追溯归 SDX；通用工程规范可脱离 Agent 使用；Agent 包开发规范归 Development。 |
| 模板与校验一致 | 每个技术包的模板、检测规则和清单声明来自同一版本化规则，`platform/validation` 只调度公开只读校验器。 |
| 引用可达 | 迁移时逐项核实现有 `contracts/` 链接与锚点，跨域导航与索引归 Agent 和模块总入口；现行文档链接与锚点可达，未落地的包目录、清单与内部文件只以代码字体或文本呈现；目标入口从本页到 6 个包 README 可达。 |
| 失败恢复 | 隔离安装或升级中发生版本、契约、审批或校验失败时，在写入前阻断或留下可核对恢复记录，保留旧版本和未受管资源。 |
