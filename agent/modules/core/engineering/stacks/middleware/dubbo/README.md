# Dubbo 工程规范包

[发布清单](manifest.yaml) · [工程策略](policy.md)

> **定位**：Engineering 的 Dubbo 中间件技术栈包（目标态，尚未拆包落地）。面向 Dubbo 服务与集成负责人，维护 Dubbo RPC 约束、与 Spring 的集成用法、版本差异、模板和只读检查。技术版本与包版本分离。

## 职责与边界

- **Dubbo 规则**：维护 Provider/Consumer 边界、接口契约、序列化、超时/重试、异常传播与服务治理规范。
- **Spring 集成**：维护 Dubbo 在 Spring 容器中的注册、配置、注解/XML 绑定与生命周期约束。启用 Spring 集成能力时按需依赖 Spring 包。
- **版本差异**：按需维护 `versions/<tech-version>/` 下的 Dubbo 版本规则、兼容差异、模板与检测项。
- **依赖**：必需依赖 Java（并因此获得 Common 的传递依赖）；直接使用 Common 契约或资源时显式声明 Common；启用 Spring 集成时按需声明 Spring 直接依赖。不得依赖 Maven。
- **不承担**：不重定义 Spring 框架通用规则、Java 语言/包结构基础规则或 Maven 构建规则；不实现 Git 操作、审批授权或正式发布。

## 目标目录树（逐项职责）

以下为最终目标态，当前工作树未落地；树内路径仅作文本说明。

```text
agent/modules/core/engineering/stacks/middleware/dubbo/  # [目标/未落地] Dubbo 独立发布包
├── README.md                                            # 本文件：边界、树、公开契约与验收
├── manifest.yaml                                        # 包身份、版本、Java/Common/按需 Spring 依赖与导出
├── contracts/
│   ├── rpc-contract.md                                  # Provider/Consumer 接口契约与方法粒度
│   ├── provider-consumer.md                             # 暴露、引用、分组、版本与调用边界
│   ├── serialization-and-exceptions.md                  # 序列化模型、异常映射与兼容约束
│   ├── timeout-retry.md                                 # 超时、重试、幂等与熔断边界
│   ├── spring-integration.md                            # Spring 容器注册、配置和生命周期集成
│   └── checks.md                                        # Dubbo 只读检测项、版本与证据规则
├── versions/
│   ├── dubbo-2.7/                                       # Dubbo 2.7 规则与模板
│   │   ├── rules.md                                     # 2.7 兼容行为与配置差异
│   │   └── templates/
│   │       ├── provider-template.java                   # 2.7 Provider 接口实现模板
│   │       ├── consumer-template.java                   # 2.7 Consumer 引用模板
│   │       └── spring-integration-template.xml          # 2.7 Spring 集成配置模板
│   └── dubbo-3.x/                                       # 按需启用 Dubbo 3 差异与模板
│       ├── rules.md                                     # 3.x 协议/注册与兼容差异
│       └── templates/
│           ├── provider-template.java                   # 3.x Provider 接口实现模板
│           ├── consumer-template.java                   # 3.x Consumer 引用模板
│           └── spring-integration-template.yaml         # 3.x Spring 集成配置模板
├── profiles/
│   ├── dubbo.yaml                                       # Dubbo 基础技术栈层
│   └── dubbo-spring.yaml                                # 启用 Spring 集成时的可选层
├── interfaces/
│   └── validation.md                                    # 对 platform/validation 的只读检查注册契约
├── src/
│   ├── rules.py                                         # Dubbo RPC/集成规则解析
│   ├── profile_layer.py                                 # Dubbo 层与按需 Spring 组合输入
│   └── checks.py                                        # Provider/Consumer、Spring 集成与配置只读检测
└── tests/
    ├── test_rpc_contract.py                             # 接口、分组、版本与异常边界
    ├── test_versions.py                                 # 2.7/3.x 规则与模板选择
    ├── test_spring_integration.py                       # 启用/未启用 Spring 的边界与检测
    └── test_profile.py                                  # 按需组合、冲突与审批不可绕过
```

## 公开入口与契约

- **清单与导出**：`manifest.yaml` 声明必需依赖 `stacks/languages/java`、直接使用 Common 时的 `common`，以及仅在启用 Spring 集成能力时需要的 `stacks/frameworks/spring`。导出 Dubbo 规则、模板、Profile 层与只读校验能力。
- **RPC 契约**：公开规则定义接口、Provider/Consumer 职责、序列化、异常、超时/重试与幂等要求；输出诊断不生成或修改业务代码。
- **按需 Spring 依赖**：未启用 Spring 集成时不安装、不加载 Spring 规则；启用后按清单加入 Spring 直接依赖并重新检查依赖闭包无环。Spring 集成的通用框架约束仍由 Spring 包拥有，本包不复制。
- **Profile 层**：基础 Dubbo 层与可选 `dubbo-spring` 层只能选择和约束 Dubbo 能力；直接消费 Common Profile 契约时声明 Common 依赖，合并与冲突处理遵循 Common，不能关闭审批。
- **版本管理**：Dubbo 技术版本由 `versions/<tech-version>/` 提供，独立于包版本与 Spring/Java 版本；不兼容组合必须阻断并说明迁移要求。
- **只读检测**：为 `platform/validation` 注册检测器，检查 Provider/Consumer 声明、Spring 注册方式、配置版本与禁用重试场景；缺少规则或输入不可读时报告未完成。

## 依赖与独立升级验收

必需直接依赖：`stacks/languages/java`；直接使用 Common 时显式依赖 `common`；启用 Spring 集成时按需依赖 `stacks/frameworks/spring`。按需技术版本：`versions/dubbo-2.7`、`versions/dubbo-3.x`。不得依赖 Maven。

- [ ] 独立清单、包版本与包内 `tests/` 回归基线齐全；清单声明 Java、按需 Common/Spring 直接依赖；不启用 Spring 时安装闭包不含 Spring，启用后闭包仍无环。
- [ ] Dubbo 2.7/3.x 规则、模板与检查器可按技术版本独立选择，与包版本分离。
- [ ] Dubbo + Spring 集成示例验证 Registry/配置、Provider/Consumer 边界及异常/重试规则；未启用 Spring 的路径不误报也不加载其规则。
- [ ] 与 Common/Java/Spring 的 Profile 合并输出完整来源和冲突；配置不能关闭审批或降低 Java/Common 底线。
- [ ] 模板与只读检测一致；检测经 `platform/validation` 调度，不增设 CLI。
- [ ] 独立升级路径分别判定包版本、RPC/公开契约与配置数据格式兼容，只改 Dubbo 及必需依赖，消费者回归通过；失败保留旧版本与恢复记录。
