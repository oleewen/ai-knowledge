# Spring 工程规范包

[发布清单](manifest.yaml) · [工程策略](policy.md)

> **定位**：Engineering 的 Spring 框架技术栈包（目标态，尚未拆包落地）。面向 Spring 工程负责人和规范维护者，维护框架用法、版本基线、模板与只读检测规则。技术版本与包发行版本分离。

## 职责与边界

- **框架用法**：维护 Spring Boot、Bean 配置、依赖注入、Web/REST、事务、校验与测试上下文等框架使用规则。
- **版本差异**：按需维护 `versions/<tech-version>/` 下的 Spring 版本基线、兼容差异、模板与检查项，不与包版本混用。
- **依赖与边界**：必需依赖 Java 包（因此传递获得 Common），并在需要直接使用 Common 的架构/设计/Profile 契约或资源时显式声明 Common 直接依赖。不得依赖 Dubbo、Maven；不反向依赖 Common。
- **不承担**：不定义 Java 语言/包结构基础规则、Dubbo 集成、Maven 构建插件或 Agent 包开发规范。通用 Spring 规则可供普通工程脱离 Agent 使用。

## 目标目录树（逐项职责）

以下为最终目标态，当前工作树未落地；树内路径仅作文本说明。

```text
agent/modules/core/engineering/stacks/frameworks/spring/  # [目标/未落地] Spring 独立发布包
├── README.md                                             # 本文件：边界、树、公开契约与验收
├── manifest.yaml                                         # 包身份、版本、Java/Common 直接依赖、能力与导出
├── contracts/
│   ├── framework-baseline.md                             # Spring Boot 基线、支持范围与兼容原则
│   ├── beans-and-di.md                                   # Bean 定义、依赖注入与配置组织
│   ├── web-api.md                                        # Controller/适配、校验、错误映射与 DTO 边界
│   ├── transactions.md                                   # 事务边界、传播规则与领域隔离
│   ├── validation-and-errors.md                          # Bean Validation 与统一异常映射
│   └── checks.md                                         # Spring 只读检测项、版本与证据规则
├── versions/
│   ├── spring-boot-2.7/                                  # Spring Boot 2.7 规则与模板
│   │   ├── rules.md                                      # 2.7 框架用法与兼容差异
│   │   └── templates/
│   │       ├── application-config-template.yaml          # 2.7 应用配置基线模板
│   │       └── web-adapter-template.java                 # 2.7 Controller/适配器模板
│   └── spring-boot-3.x/                                  # 按需启用的 Spring Boot 3 差异与模板
│       ├── rules.md                                      # 3.x 特性与迁移约束
│       └── templates/
│           ├── application-config-template.yaml          # 3.x 应用配置基线模板
│           └── web-adapter-template.java                 # 3.x Controller/适配器模板
├── profiles/
│   └── spring.yaml                                       # Spring 技术栈层：选择框架规则与阈值
├── interfaces/
│   └── validation.md                                     # 对 platform/validation 的只读检查注册契约
├── src/
│   ├── rules.py                                          # Spring 用法与版本规则解析
│   ├── profile_layer.py                                  # Spring 层选择、阈值与 Common 合并输入
│   └── checks.py                                         # 注解、边界、事务与配置只读检测
└── tests/
    ├── test_version_rules.py                             # 2.7/3.x 规则与版本选择
    ├── test_checks.py                                    # API、事务、校验与异常检测一致性
    ├── test_profile_layer.py                             # Spring 层与 Java/Common 合并及冲突
    └── test_boundaries.py                                # 不依赖 Dubbo/Maven、不绕过审批
```

## 公开入口与契约

- **清单与导出**：`manifest.yaml` 声明必需直接依赖 `stacks/languages/java`，并在直接使用 Common 规则/资源时声明 `common`；同时导出框架规则、模板、Profile 层选择与只读校验能力。
- **框架用法契约**：声明允许的 Spring 组件、Bean/依赖注入方式、Web 边界、事务与校验约定；输出为可核对的规则和诊断，不生成运行时代码或修改工程。
- **版本选择**：通过 `versions/<tech-version>/` 选择 Spring Boot 版本规则；未声明版本或跨大版本差异时明确阻断或给出迁移要求，不以包版本推断框架版本。
- **Profile 层**：提供 Spring 技术栈层配置，与 Common 默认层、Java 技术栈层和目标工程层按顺序合并；只能收紧或补充 Spring 约束，不能关闭审批。直接读取 Common 契约时在清单中显式声明依赖。
- **检测器**：只读检查 Spring 注解位置、Web/事务/校验边界与版本用法；检测结果附规则版本与证据，不可读或缺失规则时报告未完成。

## 依赖与独立升级验收

必需直接依赖：`stacks/languages/java`；直接使用 Common 时显式依赖 `common`。按需技术版本：`versions/spring-boot-2.7`、`versions/spring-boot-3.x`。不得依赖 Dubbo、Maven。

- [ ] 独立清单、包版本与包内 `tests/` 回归基线齐全；清单完整声明 Java 与按需 Common 直接依赖，仅安装所需闭包即可运行 Spring 规则和检测。
- [ ] Spring 2.7/3.x 规则、模板与检查项随技术版本独立选择；包版本升级不自动切换框架版本。
- [ ] Java + Spring 组合可复算默认→Java→Spring→目标工程合并；Spring 层不能降低 Java 底线或关闭审批。
- [ ] Spring 模板与只读检测器对同一约束给出一致结果；检测器经 `platform/validation` 注册。
- [ ] 不导入 Dubbo/Maven，不复制 Java 基础规则，不访问 Common 私有实现。
- [ ] 独立升级路径分别判定包版本、公开契约与配置数据格式兼容；只变更 Spring 及必需依赖，消费者回归通过；失败保留旧版本、规则版本与恢复条件。
