# Config 配置读写与公共结构校验独立包

> **定位**：本文是 `agent/modules/core/foundation/agent/config` 的目标态独立包设计。该包提供配置文档读取、公共结构校验、字段来源、版本兼容判断，以及经 `common/filesystem` 执行的原子保存。当前工作树尚未落地该包目录或清单；下文目录与文件均为目标树，只以文本和代码字体标注，不伪造可点击入口。

## 边界与职责

| 负责 | 不负责 | 依赖与方向 |
| --- | --- | --- |
| 读取受支持的配置文档并返回值、字段来源、未知字段和诊断 | 不定义知识库业务字段含义、联邦拓扑、命令语义或文档分类规则 | 直接运行依赖 `common/filesystem` |
| 校验公共结构：必填、类型、枚举/范围、路径形态、重复键与版本兼容 | 不决定工作区发现优先级，不替调用方推断文档根或运行目录 | 不依赖 `workspace`、`resources`、`cli` 或任何领域包 |
| 通过写入计划预览变更，并在基线一致时经 `filesystem` 原子保存 | 不擅自修复未知字段，不静默丢弃注释/未知键，不覆盖其他人的并发修改 | 通用基础不得反向依赖本包；`workspace` 可依赖本包，反向禁止 |
| 区分配置缺失、格式错误、版本不兼容、校验失败、基线冲突与写入未提交 | 不承载授权策略、不执行外部安装、不修改未受管文件 | 消费者按需声明直接依赖并只使用公开契约 |

### 读写原则

1. **读取与校验先于写入**：任何写入都必须先生成经过公共结构校验的计划；校验只读，失败不触碰目标文件。
2. **未知不等于可丢弃**：默认保留未知字段并在读取结果中报告 `UNKNOWN_FIELD`；Schema 明确禁止未知字段时才阻断，绝不以规范化或升级为名静默删除。
3. **公共结构不越界**：`config` 只校验通用结构和调用方提供的公共 Schema 约束，不把领域业务规则硬编码进本包。
4. **基线保护**：写入计划携带目标路径和读取时摘要；提交前重新核对基线，发现并发变化返回 `BASELINE_MISMATCH` 且不写入。
5. **原子与可恢复**：实际替换由 `common/filesystem` 的公开能力完成；失败时保留旧值或原有受管现场，并明确报告是否已提交。

## 文件级目标目录树（[目标/未落地]）

```text
agent/modules/core/foundation/agent/config/   # [目标/未落地] Config 独立包根（1 个发布单元）
├── README.md                                 # 本文件：边界、目标树、公开输入输出与升级验收
├── manifest.yaml                             # 包身份/版本、直接依赖 filesystem、公开能力与导出
├── contracts/                                # 配置文档、结构校验、写入与诊断契约
│   ├── config-document.md                    # 配置文档结构、字段来源、未知字段与版本字段
│   ├── schema.md                             # 公共校验规则、Schema 版本与冲突处理
│   ├── write.md                              # 写入计划、基线核对、原子替换与结果不变量
│   └── diagnostics.md                        # 缺字段、类型/范围、版本、基线、I/O 等诊断码
├── src/                                      # 内部实现（不得被跨包直接导入）
│   ├── model.py                              # 配置文档、字段来源、写入计划数据模型
│   ├── loader.py                             # 格式读取、重复键处理与只读结果
│   ├── validator.py                          # 公共结构与 Schema 校验
│   ├── store.py                              # 基于 filesystem 的原子写入与基线复核
│   ├── compatibility.py                      # 配置/清单/数据版本兼容判断
│   └── interfaces.py                         # 由 manifest 导出的稳定 Python 入口
└── tests/                                    # 包内公开契约与恢复回归
    ├── test_read.py                          # 正常读取、缺失、不可读与未知字段保留
    ├── test_validation.py                    # 必填、类型、范围、重复键与公共 Schema
    ├── test_versioning.py                    # 版本缺失、未知版本与兼容范围
    ├── test_write_plan.py                    # 预览、最小变更与基线差异
    ├── test_atomic_failure.py                # 替换失败保留旧值、备份与未提交结果
    ├── test_provenance.py                    # 字段来源、默认值与配置漂移
    └── test_contract.py                      # 公开字段、诊断码、版本与只读不变量
```

## 公开输入输出与契约

以下为**公开契约示意，不是现行函数签名**；具体格式与 Schema 由 `contracts/` 定义。

| 操作 | 公开输入 | 成功输出 | 失败处理 |
| --- | --- | --- | --- |
| 读取配置 | 配置路径或受控配置源、目标 Schema/版本、只读选项 | `ConfigDocument`：值、字段来源、未知字段、格式/Schema 版本、来源路径与诊断 | 文件缺失、不可读、格式不支持、解析失败或版本不兼容分别报告；不返回半解析的写入结果 |
| 校验配置 | 已读取的配置文档、公共 Schema/版本与调用方规则 | `ValidationReport`：是否有效、逐字段错误/警告、保留的未知字段 | 必填缺失、类型/范围错误、重复键、未知必需字段或版本不支持时明确失败；不自动修复 |
| 预览写入 | 配置文档、拟议变更、Schema/版本、期望基线摘要 | `WritePlan`：目标路径、变更字段、将写入的规范化内容、保留/规范化差异、诊断 | 无实际变化时可返回空计划；基线缺失或校验失败时不生成可执行计划 |
| 应用写入 | 调用方已授权的 `WritePlan`、提交前基线核对 | `WriteResult`：提交状态、新摘要、备份/恢复引用（若适用）、保留项 | 基线变化、权限错误、替换失败返回未提交/未知状态；不宣称成功，不覆盖并发编辑 |

```text
read_config(source, schema_ref) -> ConfigDocument | ConfigError
validate_config(document, schema_ref) -> ValidationReport | ConfigError
plan_write(document, changes, schema_ref, expected_baseline) -> WritePlan | ConfigError
apply_write(plan) -> WriteResult | ConfigError
// 只有 plan 通过校验且提交前基线未变时，apply_write 才能提交；失败不返回成功状态。
```

### 稳定性、兼容与诊断不变量

- `ConfigDocument` 记录每个字段的来源（文件值、Schema 默认值或调用方提供值）与未知字段清单；调用方可以据此区分“明确配置”与“默认值”，不把默认值误当作用户已确认事实。
- 公共结构校验覆盖必填、类型、枚举/数值范围、重复键、字段名规范与版本字段；领域含义由领域包校验，`config` 不复制领域规则。
- 配置格式、配置 Schema 和写入后数据格式分别版本化。读取方不支持某版本时返回 `CONFIG_VERSION_UNSUPPORTED`；格式无法识别返回 `FORMAT_UNSUPPORTED`；缺少必需字段返回 `REQUIRED_FIELD_MISSING`；Schema 禁止未知字段时返回 `UNKNOWN_FIELD`。
- 写入若必须重排或无法保留原格式细节，必须在 `WritePlan` 中列出规范化差异；未知字段不得因重排而消失。基线摘要不匹配返回 `BASELINE_MISMATCH`；原子提交失败返回 `WRITE_NOT_COMMITTED`，状态无法确认时明确报告未知，不能伪装为已提交。
- 工程根 `.docsconfig`、Agent 安装配置和 workspace 配置都属于配置文档；本包只负责公共读取与校验，字段的业务解释由消费契约定义。

## 依赖与独立升级验收条件

### 依赖边界

- **直接运行依赖**：`common/filesystem`。本包不依赖 `workspace`、`resources`、`cli`、`markdown`、`git` 或领域包。
- **反向边界**：通用基础不得依赖本包；`workspace` 可依赖本包读取配置，但本包不得反向依赖 `workspace` 或 Federation。
- **版本分层**：包发行版本、清单格式、配置 Schema、配置文档版本与写入结果格式分别管理；消费者按自身 Schema 版本判断兼容，不能以包版本替代。
- **与 Federation / Indexing 的边界**：Federation 通过本包读取配置并定位工作区/文档根；本包只提供公共配置读写，不解析联邦清单。Indexing 不依赖本包，文件快照基础操作使用 `common/filesystem`，有效正文区域与章节边界解析使用 `common/markdown`。

### 独立升级验收条件

- **身份与版本**：`manifest.yaml` 唯一标识 `kind + name` 和发行版本；配置文档、Schema 与公开契约版本可独立解析。
- **依赖与无环**：直接依赖只有 `common/filesystem`；最小运行闭包无环、无隐藏导入，不访问其他包私有目录。
- **公开边界**：只暴露 `contracts/` 和公开导出；配置路径由调用方提供，不用本包决定工作区发现或领域业务规则。
- **最小隔离安装**：空环境只安装 `config` 与 `filesystem` 即可完成读取、校验、预览和原子保存；不要求 `workspace`、`cli` 或领域模块。
- **契约兼容**：新增可选字段或诊断保持旧消费者可解析；破坏性 Schema/默认值/未知字段策略变化须升级契约并给明确不兼容诊断，不得静默修复旧数据。
- **失败与恢复**：覆盖缺文件、不可读、格式/版本不支持、重复键、必填缺失、类型/范围错误、基线冲突、替换失败和中断后状态不明；失败不损坏旧值、保留恢复依据。
- **消费者回归**：用 `workspace` 及一个代表性配置消费者验证字段来源、未知字段保留、版本升级和三方并发写入；升级须回归 `filesystem` 的兼容版本。
- **可复现性**：相同输入与 Schema 生成确定性的读取报告与写入计划摘要；固定测试夹具可在隔离目录复现通过，不依赖网络或未声明的全局环境。

## 相关入口

- 兄弟包：[Workspace](../workspace/README.md) · [Resources](../resources/README.md) · [CLI](../cli/README.md)
- 总体架构与依赖方向：[Agent 模块化架构设计](../../../../../DESIGN.md)
- 文档与入口体例：[Markdown 文档规范](../../../writing/contracts/documents/markdown.md)
