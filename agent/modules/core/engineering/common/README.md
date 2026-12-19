# Common 通用工程规范包

[发布清单](manifest.yaml) · [工程策略](policy.md)

> **定位**：Engineering 的通用规则与 Profile 包（目标态，尚未拆包落地）。它面向普通工程使用者和工程规范维护者，定义不依赖具体 Java/Spring/Dubbo/Maven 的架构、设计、编码、构建、测试与 Git 审批规则，并提供可校验的 Profile 合并约束。

## 职责与边界

- **通用原则与架构**：`common/contracts/architecture/` 维护架构委员会负责的 MP/AP、DDD 建模、分层与六边形架构原则；知识原则 KP 归知识领域，不在本包复制。
- **设计、编码、构建与测试**：`design/` 维护组件、接口与数据设计；`coding/` 维护命名、可读性、异常、日志与注释；`build/` 维护依赖、制品与可复现构建；`testing/` 维护测试策略和质量指标。
- **Git 规则**：`git/` 只维护审批、提交、分支和评审规则；实际 Git 操作归 Foundation，授权有效性归 Collaboration，正式发布标题与标签归 Distribution。
- **Profile**：`profiles/` 定义默认/技术栈/目标工程的选用、阈值与冲突处理；配置只能收窄或提高要求，不能绕过强制审批。合并只读，不写文件。
- **格式与校验资产**：按共同阅读和修改场景合并规则文件，按需维护 Markdown 语义、YAML 规则、JSON Schema 与只读校验器；由 `platform/validation` 调度公开校验器，不另设 Engineering 统一 CLI。
- **不承担**：不维护 Java/Spring/Dubbo/Maven 的具体技术模板、版本差异或检测工具；不定义 Agent 包清单、模块布局、Skill 布局。通用工程规范可由普通工程独立安装使用，不依赖 Agent 运行时。
- **公开消费约定**：其他包直接使用本包的 Profile、规则或只读校验能力时必须显式声明对 Common 的直接依赖，不能依赖传递依赖。

## 目标目录树（逐项职责）

以下为最终目标态，当前工作树未落地。树内路径仅作文本说明，不生成可点击链接。

```text
agent/modules/core/engineering/common/                 # [目标/未落地] Common 独立发布包
├── README.md                                          # 本文件：边界、文件职责、公开契约与升级验收
├── manifest.yaml                                      # 包身份、发行版本、直接依赖、能力、导出与兼容范围
├── contracts/
│   ├── architecture/
│   │   ├── principles.md                              # MP/AP 架构原则；归 Architecture Board
│   │   ├── ddd-modeling.md                            # 统一语言、聚合、实体、值对象与领域事件
│   │   ├── layering.md                                # 分层职责、允许的依赖方向与禁止反向调用
│   │   └── hexagonal.md                               # 端口、适配器与业务核心隔离
│   ├── design/
│   │   └── design-guidelines.md                       # 组件、接口、数据设计与设计评审检查
│   ├── coding/
│   │   ├── naming.md                                  # 通用命名与统一语言约束
│   │   ├── readability.md                             # 可读性、复杂度与结构清晰度
│   │   ├── exceptions.md                              # 异常分类、抛出与处置边界
│   │   ├── logging.md                                 # 日志级别、结构化信息和敏感信息约束
│   │   └── comments.md                                # 注释与 Javadoc/接口说明要求
│   ├── build/
│   │   ├── dependencies.md                            # 直接依赖、版本锁定与依赖审计规则
│   │   ├── artifacts.md                               # 制品边界、摘要与可追溯性
│   │   └── reproducible-builds.md                     # 固定输入、可复现构建与失败处置
│   ├── testing/
│   │   ├── strategy.md                                # 测试分层、责任边界与回归策略
│   │   └── quality-metrics.md                         # 覆盖率、复杂度和质量阈值
│   ├── git/
│   │   ├── approvals.md                               # 提交、推送、合并的强制审批规则
│   │   ├── commits.md                                 # 提交信息格式与原子提交要求
│   │   ├── branches.md                                # 分支命名、保护与合并策略
│   │   └── reviews.md                                 # 评审范围、证据与关闭条件
│   ├── profiles/
│   │   ├── selection.md                               # 默认、技术栈、目标工程三层选用规则
│   │   ├── thresholds.md                              # 可调阈值、取值范围与收紧方向
│   │   └── conflict-resolution.md                     # 字段合并、冲突来源与阻断规则
│   └── formats/
│       ├── markdown-semantics.md                      # 规则文件的 Markdown 语义与结构约束
│       └── yaml-rules.yaml                            # 规则数据的 YAML 结构、范围与校验规则
├── profiles/
│   ├── default.yaml                                   # Common 默认层配置
│   ├── schema.json                                    # Profile 结构与版本校验 Schema
│   └── examples/
│       └── java-spring-project.yaml                    # Java + Spring 组合与项目覆写示例
├── interfaces/
│   └── validation.md                                  # 对 platform/validation 的只读公开校验契约
├── src/
│   ├── profile_model.py                               # Profile 数据模型与版本范围解析
│   ├── merge.py                                       # 三层合并、来源追踪与冲突检测
│   └── validate.py                                    # 规则一致性、阈值与审批不可绕过检查
└── tests/
    ├── test_profiles.py                               # 层级合并、默认值与来源追踪
    ├── test_conflicts.py                              # 阈值冲突、未知字段和阻断诊断
    ├── test_approval.py                               # 配置不得关闭或绕过审批
    └── test_ownership.py                              # 原则、Git、授权与发布职责边界
```

## 公开入口与契约

- **清单导出**：`manifest.yaml` 声明规则资源、Profile Schema/默认配置、只读校验能力和公开入口；跨包只消费 `exports` 与声明能力，不访问 `src/` 内部实现。
- **规则资源**：架构、设计、编码、构建、测试与 Git 规则以稳定契约版本发布；每份规则标注所有权和适用范围，不把知识领域 KP、SDX 阶段产物或 Agent 开发规范复制进来。
- **Profile 合并**：输入为默认层、选定的技术栈层、目标工程层及各自契约版本；输出为生效字段、来源、覆盖记录、冲突诊断与兼容结论。输入不确定、审批被关闭或阈值越界时必须返回阻断结果，不得写出“已通过”。
- **审批门禁**：审批规则是任意 Profile 层的不可覆盖约束。可配置项只能在本包声明的范围内收紧；移除审批、伪造批准或把授权有效性混入配置均判失败。授权有效性仍由 Collaboration 提供。
- **只读校验**：提供公开校验契约供 `platform/validation` 调度；校验器不提供 CLI，不修改仓库、配置或规则文件，发现不可读依赖时报告未完成。
- **版本分离**：包发行版本、Profile Schema 版本、规则契约版本和目标工程参数版本分别判定兼容；技术版本不写入本包，由具体技术栈包维护。

## 依赖与独立升级验收

本包无必需的 Agent 运行时依赖，可脱离 Agent 使用；直接使用本包的其他包必须显式声明 Common 依赖。若未来实际调用 Foundation 的文件或 Markdown 能力，另行声明直接依赖并纳入无环检查。

- [ ] 独立清单、包版本与包内 `tests/` 回归基线齐全；空环境仅安装 Common 即可解析并校验默认 Profile。
- [ ] Java + Spring 示例完成默认→技术栈→目标工程合并；提高阈值生效，降低底线或关闭审批被阻断并给出冲突来源。
- [ ] 直接依赖完整，所有可选组合无环；Common 不反向依赖任何技术栈、Agent 基础或 Distribution。
- [ ] MP/AP、DDD、分层与六边形归本包架构契约；KP 归知识领域，SDX 阶段产物归 SDX，Git 操作归 Foundation，授权有效性归 Collaboration，正式发布归 Distribution。
- [ ] 每个公开规则有对应只读检查或机器可核对的 Schema 约束，模板与校验版本一致。
- [ ] 独立升级路径分别判定包版本、规则/公开契约与配置数据格式兼容；只变更目标包及必需依赖，受影响消费者回归通过；失败保留旧版本并可核对恢复条件。
