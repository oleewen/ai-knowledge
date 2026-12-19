# Maven 工程规范包

[发布清单](manifest.yaml) · [工程策略](policy.md)

> **定位**：Engineering 的 Maven 构建工具技术栈包（目标态，尚未拆包落地）。面向构建与发布工程负责人，维护父 POM、依赖/版本锁定、编译/打包、可复现构建、质量门禁、模板和只读检测。包版本与技术版本独立。

## 职责与边界

- **Maven 构建规则**：维护多模块父 POM、`revision`/BOM 管理、模块边界、编译与打包生命周期、依赖分析和可复现制品要求。
- **依赖与版本策略**：维护 Maven 侧依赖声明、传递依赖收敛、冲突/漏洞门禁和版本范围检查；不替代 Distribution 的求解与发行。
- **按需技术依赖**：基础功能依赖 Common；实际面向 Java 或 Spring 工程启用对应规则/模板时，按需依赖 Java 或 Spring，并确保所需直接依赖显式声明。不得反向依赖 Common。
- **不承担**：不定义 Java 语言规则、Spring 框架用法或 Dubbo 集成；不执行正式版本求解、安装、发布标签或 Git 操作。普通 Maven 工程可脱离 Agent 使用本包。

## 目标目录树（逐项职责）

以下为最终目标态，当前工作树未落地；树内路径仅作文本说明。

```text
agent/modules/core/engineering/stacks/build-tools/maven/  # [目标/未落地] Maven 独立发布包
├── README.md                                              # 本文件：边界、树、公开契约与验收
├── manifest.yaml                                          # 包身份、版本、Common/按需 Java/Spring 依赖与导出
├── contracts/
│   ├── multi-module.md                                    # 父 POM、模块聚合与 reactor 边界
│   ├── dependency-management.md                           # dependencyManagement、revision 与 BOM 约束
│   ├── compilation-packaging.md                           # 编译目标、打包产物与制品内容
│   ├── reproducible-builds.md                             # 固定输入、时间戳/顺序与可复现校验
│   ├── quality-gates.md                                   # 警告、覆盖率、漏洞与静态检查门禁
│   └── checks.md                                          # Maven 只读检测项、版本与证据规则
├── versions/
│   ├── maven-3.6/                                         # Maven 3.6 基线与兼容规则
│   │   ├── rules.md                                      # 3.6 插件/生命周期差异
│   │   └── templates/
│   │       ├── parent-pom-template.xml                   # 3.6 父 POM 与版本管理模板
│   │       └── module-pom-template.xml                   # 3.6 模块 POM 模板
│   └── maven-3.9/                                        # 按需启用的 Maven 3.9 差异与模板
│       ├── rules.md                                      # 3.9 行为与插件差异
│       └── templates/
│           ├── parent-pom-template.xml                   # 3.9 父 POM 覆盖模板
│           └── module-pom-template.xml                   # 3.9 模块 POM 覆盖模板
├── profiles/
│   ├── maven.yaml                                        # Maven 基础技术栈层
│   ├── maven-java.yaml                                   # 启用 Java 组合时的可选层
│   └── maven-spring.yaml                                 # 启用 Spring 组合时的可选层
├── interfaces/
│   └── validation.md                                     # 对 platform/validation 的只读检查注册契约
├── src/
│   ├── pom_model.py                                      # 父 POM、模块与 dependencyManagement 解析
│   ├── rules.py                                          # 构建、依赖、可复现与门禁规则
│   ├── profile_layer.py                                  # Maven 层与按需 Java/Spring 组合
│   └── checks.py                                         # POM、插件、依赖与制品配置只读检测
└── tests/
    ├── test_pom_model.py                                 # 多模块、父 POM 与依赖管理
    ├── test_reproducibility.py                           # 可复现输入与制品一致性
    ├── test_checks.py                                    # 编译、打包、警告、漏洞与依赖检测
    └── test_profile.py                                   # 按需 Java/Spring 组合、冲突与无环
```

## 公开入口与契约

- **清单与导出**：`manifest.yaml` 始终声明 `common` 直接依赖；按需启用 Java 或 Spring 规则/模板时声明对应直接依赖，并导出 Maven 规则、版本模板、Profile 层和只读校验能力。
- **构建契约**：定义父 POM、模块聚合、依赖管理、编译/打包、可复现与门禁规则；输出可核对结论，不执行 `mvn` 写操作或自动修改 POM。
- **按需 Java/Spring 组合**：未选择时不加载、不安装对应技术包；选择后显式声明直接依赖并检查闭包无环。Maven 规则不能覆盖 Java/Spring 语言底线或 Spring 框架约束，Phase/插件配置不得跳过审批或发布门禁。
- **版本分离**：`versions/<tech-version>/` 管理 Maven 技术版本差异；包版本、Java/Spring 版本和 Maven 版本独立判定兼容，未声明组合阻断。
- **Profile 层**：`maven.yaml` 与可选组合层按 Common 的合并契约叠加，输出来源、覆盖与冲突；项目只能收紧允许的阈值，强制审批不能被配置关闭。
- **只读检测**：为 `platform/validation` 注册检查器，核验 POM 结构、依赖锁定、制品可复现与质量门禁声明；缺失或不可读依赖报告未完成。

## 依赖与独立升级验收

必需直接依赖：`common`。按需直接依赖：`stacks/languages/java` 或 `stacks/frameworks/spring`（实际启用时显式声明）。按需技术版本：`versions/maven-3.6`、`versions/maven-3.9`。

- [ ] 独立清单、包版本与包内 `tests/` 回归基线齐全；仅安装 Common + Maven 可运行基础 Maven 规则/检查，启用 Java 或 Spring 时才加入对应直接依赖并保持无环。
- [ ] 多模块、依赖管理、编译打包、可复现构建与质量门禁各有公开契约和一致检测。
- [ ] Maven + Java、Maven + Spring 组合可复算 Profile 合并，覆盖来源清晰，配置不能跳过审批或降低底线。
- [ ] Maven 技术版本与包版本独立选择；缺失/不兼容版本在写入前阻断。
- [ ] 模板与只读检测来自同一规则版本；只经 `platform/validation` 注册，不设 Engineering CLI。
- [ ] 独立升级路径分别判定包版本、构建/公开契约与 POM/制品数据格式兼容，只改 Maven 及必需依赖，消费者回归通过；失败保留旧版本、制品和恢复条件。
