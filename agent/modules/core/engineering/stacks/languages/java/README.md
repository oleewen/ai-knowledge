# Java 工程规范包

[发布清单](manifest.yaml) · [工程策略](policy.md)

> **定位**：Engineering 的 Java 语言技术栈包（目标态，尚未拆包落地）。面向 Java 工程负责人、规范维护者与只读校验器作者，维护 Java 语言版本底线、架构到包结构的映射、Java 专属模板与检测规则。技术版本与包发行版本分离。

## 职责与边界

- **语言与版本规则**：维护 Java 17+ 等语言基线及按需启用的更高版本条款，差异放在 `versions/<tech-version>/`。
- **架构到包结构**：维护项目分层模块、聚合目录、接口/实现边界到 Java 包名与依赖方向的映射；架构原则本身归 `common/contracts/architecture/`，本包只把原则映射到 Java 结构。
- **Java 专属编码规则**：命名/分层对象映射、异常与日志落地、数据访问接口隔离等 Java 实现约束。
- **模板与只读检测**：维护 Java 脚手架模板、检查清单和只读检测器，供 `platform/validation` 调度；不设独立 CLI。
- **依赖**：必需依赖 Common 的架构、编码、测试与 Profile 规则；不得依赖 Spring、Dubbo 或 Maven，避免框架绑定。Spring/Dubbo 直接使用 Common 时仍须自行声明 Common，本包不替其代理依赖。
- **不承担**：不定义 Spring 框架用法、Dubbo 集成、Maven 打包规则或 Agent 包开发规范。Java 语言规则可供普通 Java 工程脱离 Agent 使用。

## 目标目录树（逐项职责）

以下为最终目标态，当前工作树未落地；树内路径仅作文本说明。

```text
agent/modules/core/engineering/stacks/languages/java/  # [目标/未落地] Java 独立发布包
├── README.md                                           # 本文件：边界、树、公开契约与验收
├── manifest.yaml                                       # 包身份、版本、Common 直接依赖、能力与导出
├── contracts/
│   ├── language-baseline.md                            # Java 17+ 基线与受支持语言特性
│   ├── naming.md                                       # Java 类型、方法、变量与包命名映射
│   ├── types-and-interfaces.md                         # 接口、类、JavaDoc 与分层对象命名
│   ├── exceptions-logging.md                           # Java 异常类型、错误码与日志落点
│   ├── package-structure.md                            # 架构分层/六边形映射到 Java 模块与包
│   └── checks.md                                       # Java 只读检测项、版本和证据规则
├── versions/
│   ├── java-17/                                        # Java 17 LTS 差异与模板覆盖
│   │   ├── rules.md                                    # 语言特性与兼容边界
│   │   └── templates/
│   │       ├── parent-pom-template.xml                 # Java 17 编译与父 POM 模板
│   │       └── module-structure-template.md            # Java 17 分层模块与包目录模板
│   └── java-21/                                        # 按需启用 Java 21 差异与模板
│       ├── rules.md                                    # 增量特性与兼容要求
│       └── templates/
│           ├── parent-pom-template.xml                 # Java 21 编译与父 POM 模板
│           └── module-structure-template.md            # Java 21 分层模块覆盖模板
├── profiles/
│   └── java.yaml                                       # Java 技术栈层：只选择 Java 规则和阈值
├── interfaces/
│   └── validation.md                                   # 对 platform/validation 的只读检查注册契约
├── src/
│   ├── package_map.py                                  # 架构角色到 Java 包结构和依赖方向映射
│   ├── rules.py                                        # Java 语言与编码规则解析
│   └── checks.py                                       # 只读结构、命名与依赖方向检测
└── tests/
    ├── test_package_map.py                             # 分层/六边形到包结构的正反例
    ├── test_versions.py                                # 17/21 规则切换与兼容边界
    ├── test_rules.py                                   # 命名、异常、日志规则的检测一致性
    └── test_profile.py                                 # Java 层与 Common 合并、不得越权覆盖
```

## 公开入口与契约

- **清单与导出**：`manifest.yaml` 声明包版本、直接依赖 `common`、Java 规则资源、模板、`versions/` 选择器和只读校验能力；跨包不读取 `src/` 私有实现。
- **架构映射**：公开契约将 Common 的架构角色映射到 Java 模块/包/依赖方向；消费者提交项目结构或声明分类，得到确定性映射与违规诊断，不修改项目文件。
- **规则选择**：调用方按目标 Java 版本选择 `versions/<tech-version>/`；技术版本独立于包版本，未声明的技术版本不被默认接受。与 Common 默认层、目标工程层合并使用 Common 的 Profile 合并契约。
- **检测器**：只读检查 Java 命名、分层依赖、JavaDoc/异常/日志覆盖等；检测器版本与模板和规则来自同一发布，检查缺项或不可读输入报告未完成，不返回通过。
- **边界声明**：仅处理 Java 语言与结构映射；Spring 注解/框架规则、Dubbo 协议与 Maven 构建由对应包维护，本包不复制规则或模板。

## 依赖与独立升级验收

必需直接依赖：`common`。可选技术版本：`versions/java-17`、`versions/java-21`（按需选择）；不依赖 Spring、Dubbo、Maven。

- [ ] 独立清单、包版本与包内 `tests/` 回归基线齐全；清单声明 Common 直接依赖；仅安装 Common + Java 即可运行 Java 规则和只读检查，不拉入其他技术栈包。
- [ ] Java 17 与 Java 21 规则/模板可独立选择，技术版本与包发行版本分离；缺失或不支持版本时明确阻断。
- [ ] 架构原则→Java 包结构/依赖方向有正向和反向样例；分层越界被检测。
- [ ] Java 模板与检测器对同一规则给出一致结论；不通过 `platform/validation` 之外的 CLI 执行。
- [ ] 与 Common 合并时技术栈层只能选择/收紧 Java 范围，不覆盖架构原则或强制审批。
- [ ] 独立升级路径分别判定包版本、规则/公开契约与配置数据格式兼容，只变更 Java 及必需的 Common 依赖，消费者回归通过；失败保留旧版本并报告恢复条件，运行闭包无环且 Java 不导入 Spring/Dubbo/Maven 或私有实现。
