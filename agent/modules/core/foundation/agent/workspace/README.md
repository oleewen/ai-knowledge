# Workspace 工作区发现与上下文独立包

> 版本 2026.1219.1 的[清单](manifest.yaml)导出 [Python API](__init__.py)，入口为 discover 和 runtime_scripts。下文的目标目录和契约示例供后续扩展，实际交付范围以清单为准。

## 边界与职责

| 负责 | 不负责 | 依赖与方向 |
| --- | --- | --- |
| 从显式请求、工程配置和调用方提供的根目录组合工作区上下文 | 不解析 `knowledge-links.yaml` 或其他联邦清单，不决定联邦拓扑、槽位和锁顺序 | 直接运行依赖 `common/filesystem`、`agent/config` 和兼容库 `scripts/lib` 的 `docs_core`；不得静态依赖 `cli`、`resources` 或任何领域包 |
| 定位仓库根、文档根和本机运行目录锚点，校验目录归属与越界 | 不凭当前目录、扫描顺序或目录深度猜测工作区；不自动创建运行目录 | 不依赖 `Federation`、`Indexing`、`Ontology`、`Instance` 或 `Writing` |
| 返回不可变上下文、解析依据、候选路径和稳定诊断 | 不解析知识实体，不决定文档层业务语义，不替代 `common/markdown` 或 `common/filesystem` | 通用基础 `common/` 不得反向依赖本包；本包不得形成运行依赖环 |
| 支持显式换根和重新定位，报告多根歧义、配置漂移与权限失败 | 不静默修正配置，不覆盖已有上下文，不在失败时退化为任意候选 | Federation 按实际调用声明直接依赖并只消费公开契约 |

### 发现与定位原则

1. **显式优先且可追溯**：调用方显式传入的工作区、仓库或文档根具有最高优先级；若覆盖了配置值，结果必须记录覆盖项与来源，不能省略依据。
2. **配置读取交给 `config`**：只通过 `agent/config` 的公开读取与校验接口取得配置值和来源，不自行解析配置文件格式，不复制配置 Schema。
3. **多根必须消歧**：同一优先级出现多个候选时返回歧义诊断并列出全部候选；只有调用方给出明确选择器后才解析，不按字符串排序取第一个。
4. **只读发现**：发现、定位、换根计算均不写入文件系统，不创建目录，不修改配置；需要持久化时由调用方经 `config` 和授权流程执行。
5. **边界先于结果**：路径规范化、软链和越界检查通过 `common/filesystem` 完成；未通过边界检查的路径不进入成功上下文。

## 文件级目标目录树（[目标/未落地]）

```text
agent/modules/core/foundation/agent/workspace/   # [目标/未落地] Workspace 独立包根（1 个发布单元）
├── README.md                                    # 本文件：边界、目标树、公开输入输出与升级验收
├── manifest.yaml                                # 包身份/版本、直接依赖 filesystem/config、公开能力与导出
├── contracts/                                   # 公开上下文、发现、定位与诊断契约
│   ├── workspace-context.md                     # WorkspaceContext 字段、不变量、来源与契约版本
│   ├── discovery.md                             # 显式/配置优先级、上溯终止、多根歧义与换根规则
│   ├── layout.md                                # 仓库根、文档根、运行目录锚点及包含关系
│   └── diagnostics.md                           # 缺失、歧义、漂移、越界、权限等稳定诊断码
├── src/                                         # 内部实现（不得被跨包直接导入）
│   ├── model.py                                 # 不可变上下文与候选根数据模型
│   ├── discovery.py                             # 从请求与 config 读取结果组合候选
│   ├── layout.py                                # 仓库/文档根布局关系与边界校验
│   ├── locations.py                             # 本机运行目录锚点定位与来源记录
│   ├── validation.py                            # 多根消歧、配置归属与路径安全检查
│   └── interfaces.py                            # 由 manifest 导出的稳定 Python 入口
└── tests/                                       # 包内公开契约与回归测试
    ├── test_discovery.py                        # 显式/配置优先级、上溯终止与缺失
    ├── test_layout.py                           # 仓库/文档根包含关系与越界拒绝
    ├── test_locations.py                        # 运行目录锚点定位与缺失诊断
    ├── test_conflicts.py                        # 多根歧义、覆盖记录与配置漂移
    ├── test_change_root.py                      # 显式换根、旧上下文不变与不可读路径
    └── test_contract.py                         # 公开字段、诊断码、版本与只读不变量
```

## 公开输入输出与契约

以下为**公开契约示意，不是现行函数签名**；语言绑定、Schema 和版本由 `contracts/` 定义。

| 操作 | 公开输入 | 成功输出 | 失败处理 |
| --- | --- | --- | --- |
| 发现上下文 | 起始路径、可选显式工作区/仓库/文档根、可用的配置读取结果、路径策略 | 不可变 `WorkspaceContext`：规范化根、来源与覆盖依据、候选诊断 | 缺失配置或工作区、多个候选、越界、不可读分别返回稳定诊断；不返回猜测上下文 |
| 定位文档根 | 已发现的上下文、可选层/文档标识或明确选择器 | 一个或多个已验证的文档根，附来源、规范路径与包含关系 | 文档根不在仓库内、选择器不匹配或存在多个候选时拒绝；不悄悄回退到仓库根 |
| 定位本机运行目录锚点 | 已发现的上下文、配置中的运行目录键或调用方提供的锚点 | 只读的 `runtime_root` 定位结果及来源；目录是否存在单独报告 | 未配置、歧义或越界时不创建目录，返回诊断交由调用方决策 |
| 显式换根 | 当前上下文、新的起始路径或显式根、允许覆盖的范围 | 新的不可变上下文；旧上下文不被修改 | 新根无效、歧义或与已选范围冲突时保留旧上下文并失败 |

```text
discover_workspace(request) -> WorkspaceContext | WorkspaceError
WorkspaceContext = {
  contract_version,
  workspace_root,
  repo_root,
  doc_roots: [{ path, source, containment }],
  runtime_root?: { path, source },
  resolution_basis: [{ field, value, source, overridden }],
  diagnostics: [{ code, message, candidates?, path? }]
}
// 任一必需字段无法唯一确定或越界时，不返回可供写入使用的成功上下文。
```

### 路径、来源与诊断不变量

- 输出路径以 `common/filesystem` 规范化后的真实路径为准，同时保留调用方输入的原始值用于审计；不得把未规范化路径暴露为可用于跨库写入的根。
- `doc_roots` 必须位于已确认的仓库根之内，或由公开契约显式声明为受允许的外部文档根；越界和软链逃逸均返回 `PATH_ESCAPE`，不进入成功结果。
- `resolution_basis` 记录每个关键字段来自显式请求还是配置，并标明是否覆盖配置；配置归属与仓库路径不一致时返回 `CONFIG_OWNER_MISMATCH`。
- 多根歧义返回 `AMBIGUOUS_WORKSPACE` 或 `AMBIGUOUS_DOC_ROOT` 并列出全部候选；配置缺失返回 `CONFIG_MISSING`；工作区或文档根缺失返回 `WORKSPACE_NOT_FOUND` / `DOC_ROOT_NOT_FOUND`；路径不可读返回 `UNREADABLE_PATH`。
- `runtime_root` 只是本机运行目录的定位锚点；`workspace` 不创建目录、不管理进程，也不替代 `common/runtime` 的进程与临时目录能力。

## 对 Federation 的公开供给

| 消费方 | Workspace 提供 | Workspace 明确不提供 |
| --- | --- | --- |
| Federation | 通过公开契约提供工作区根、仓库根、文档根列表和本机运行目录锚点，并附解析来源与边界校验结果 | 不解析 `knowledge-links.yaml`，不计算联邦拓扑或归属，不决定锁顺序、事务语义或跨库写入策略；不反向依赖 Federation |
| 其他 Agent 消费方 | 按需获取同一工作区上下文与配置/显式来源依据，避免自行猜目录 | 不提供配置写入、资源内容解析、命令发现或知识实体身份判断 |

Federation 只能消费本包公开能力，并在自己的清单中声明对 `workspace`、`config`、`filesystem` 及所需其他提供方的直接依赖；不得从本包私有目录或内部实现读取路径。

## 依赖与独立升级验收条件

### 依赖边界

- **直接运行依赖**：`agent/config`、`common/filesystem`、`scripts/lib`。`workspace` 不依赖 `resources`、`cli`、`markdown`、`logging`、`git` 或任何知识领域包。
- **反向边界**：通用基础不得依赖本包；`config` 不得依赖 `workspace`；Federation、Indexing 等消费方按需声明，Foundation 不反向依赖它们。
- **版本分层**：包发行版本、清单格式、`WorkspaceContext` 公开契约和定位结果中的路径/诊断数据格式分别管理，不能用包日期代替兼容判定。
- **与 Federation / Indexing 的边界**：Federation 通过本包（配合 `config` 与 `common/filesystem`）取得工作区、文档根和本机运行目录定位，并自行声明直接依赖；本包不解析联邦清单。Indexing 的文件快照基础操作由 `common/filesystem` 提供，有效 Markdown 正文区域与章节边界由 `common/markdown` 提供，不通过本包替代其解析或快照职责。

### 独立升级验收条件

- **身份与版本**：`manifest.yaml` 唯一标识 `kind + name` 与发行版本；上下文契约版本可解析，同环境同名包只激活一个版本。
- **依赖与无环**：直接依赖与实际公开调用一致；最小闭包只含 `workspace`、`config`、`filesystem`、`scripts/lib`，无反向依赖或运行环。
- **公开边界**：只暴露 `contracts/` 与公开导出；跨包调用不读取 `src/`、私有配置或 `agent/dev/`；不加载或解析 Federation 清单。
- **最小隔离安装**：在空环境点名 `workspace` 后，验证 `config`、`filesystem` 和兼容库 `scripts/lib` 随闭包安装，分别检查上下文发现和脚本定位；不要求安装 CLI、resources 或任何知识库模块。
- **契约兼容**：上下文字段、优先级、越界规则或诊断语义发生破坏性变化时升级公开契约并提供明确不兼容诊断；新增可选字段保持旧消费者可解析。
- **失败与恢复**：缺失配置、多根歧义、软链越界、权限错误、配置漂移和并发换根均返回稳定失败；旧上下文保持不变，不产生写入或隐式修复。
- **消费者回归**：在隔离安装中用 Federation 公开契约验证多文档根、运行目录锚点、换根和失败诊断；升级须回归 `config` 与 `filesystem` 的代表性兼容版本。
- **可复现性**：固定清单、依赖与测试夹具可复现通过结果；不依赖当前目录偶然状态、网络或宿主环境变量中未声明的路径。

## 相关入口

- 兄弟包：[Config](../config/README.md) · [Resources](../resources/README.md) · [CLI](../cli/README.md)
- 总体架构与依赖方向：[Agent 模块化架构设计](../../../../../DESIGN.md)
- 文档与入口体例：[Markdown 文档规范](../../../writing/contracts/documents/markdown.md)
