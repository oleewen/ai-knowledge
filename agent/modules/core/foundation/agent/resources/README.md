# Resources 公开资源定位独立包

> **定位**：本文是 `agent/modules/core/foundation/agent/resources` 的目标态独立包设计。该包按公开声明中的逻辑名定位包内资源，校验声明归属、版本范围与路径边界，并报告缺失、歧义和越界。当前工作树尚未落地该包目录或清单；下文目录与文件均为目标树，只以文本和代码字体标注，不伪造可点击入口。

## 边界与职责

| 负责 | 不负责 | 依赖与方向 |
| --- | --- | --- |
| 读取公开清单中的资源声明，按稳定逻辑名或包身份返回资源定位结果 | 不扫描私有 `src/`、未声明脚本或任意安装目录来猜资源 | 直接运行依赖 `common/filesystem` |
| 校验包身份、资源键、契约/格式版本和声明冲突 | 不执行资源，不解释领域内容（如本体、Markdown 规则、命令或知识实体） | 不依赖 `workspace`、`config`、`cli` 或领域包 |
| 检查真实路径仍在所属包和安装根之内，拒绝穿越与软链逃逸 | 不决定安装、升级、卸载或文件所有权策略 | 通用基础不得反向依赖本包 |
| 区分源码树与安装树中的同一逻辑资源，报告缺失与歧义 | 不复制资源、不改写文件、不把资源来源当作已安装命令 | 消费者按需声明直接依赖并只使用公开契约 |

### 解析原则

1. **只认公开声明**：可发现的资源必须出现在公开清单的导出或资源声明中；未声明的文件即使存在，也返回 `RESOURCE_NOT_DECLARED`。
2. **精确引用优先**：优先按 `(包身份, 资源键)` 精确解析；只在调用方允许跨包查找时按逻辑名或能力名搜索，结果不唯一就报告全部候选，不按遍历顺序选择。
3. **归属先于存在**：先验证包身份唯一、声明有效且路径规范化后仍位于包和根内；再确认文件/目录存在与可读。
4. **源码与安装同构**：同一逻辑资源在源码树和安装树中应返回一致的包身份、资源键、相对位置与来源类型（`source` / `installed`）；安装排除规则由分发方决定，本包只报告实际缺失。
5. **只读定位**：解析、列举与核验均不修改资源或安装树，不联网、不隐式安装或替换来源。

## 文件级目标目录树（[目标/未落地]）

```text
agent/modules/core/foundation/agent/resources/   # [目标/未落地] Resources 独立包根（1 个发布单元）
├── README.md                                    # 本文件：边界、目标树、公开输入输出与升级验收
├── manifest.yaml                                # 包身份/版本、直接依赖 filesystem、公开能力与导出
├── contracts/                                   # 资源身份、解析、边界与诊断契约
│   ├── resource-identity.md                     # 包身份、资源键、逻辑名、能力名与版本字段
│   ├── resolution.md                            # 精确/按名解析、候选顺序、源码树/安装树结果
│   ├── boundaries.md                            # 包内归属、根包含、软链/穿越与可读性规则
│   └── diagnostics.md                           # 缺失、歧义、冲突、越界、不可读与版本诊断码
├── src/                                         # 内部实现（不得被跨包直接导入）
│   ├── model.py                                 # 资源标识、定位结果与候选数据模型
│   ├── declarations.py                          # 公开资源声明解析与基本校验
│   ├── locator.py                               # 精确/按名解析与来源树定位
│   ├── boundary.py                              # 路径归属、包含关系与软链逃逸检查
│   ├── compatibility.py                         # 包/清单/资源契约/数据格式兼容判定
│   └── interfaces.py                            # 由 manifest 导出的稳定 Python 入口
└── tests/                                       # 包内公开契约与边界回归
    ├── test_resolve.py                          # 精确键、按名解析与稳定来源字段
    ├── test_identity_conflict.py                # 重名包、重复资源键与多提供方歧义
    ├── test_missing.py                          # 未声明、文件缺失、不可读与安装排除
    ├── test_boundaries.py                       # 目录穿越、软链逃逸与根外路径拒绝
    ├── test_install_tree.py                     # 源码树/安装树同构与相对位置一致
    ├── test_versioning.py                       # 清单/资源契约/数据格式不兼容
    └── test_contract.py                         # 公开字段、诊断码、版本与只读不变量
```

## 公开输入输出与契约

以下为**公开契约示意，不是现行函数签名**；完整字段和版本由 `contracts/` 定义。

| 操作 | 公开输入 | 成功输出 | 失败处理 |
| --- | --- | --- | --- |
| 解析资源 | 安装/源码根、精确的包身份 + 资源键，或允许按名查找的逻辑名/能力名、所需契约范围 | `ResourceLocator`：包身份与版本、资源键、契约版本、规范路径、相对位置、`root_kind` 与解析依据 | 包或资源缺失、未声明、多候选、版本不支持、越界或不可读分别返回稳定诊断 |
| 列举公开资源 | 根目录、可选包身份过滤、契约版本范围 | 仅含公开声明的 `ResourceCatalog` 与逐项诊断；不列私有文件 | 不可读/不合规清单隔离并报告，不阻断其余有效声明 |
| 核验定位结果 | `ResourceLocator`、期望根与可选摘要/格式约束 | 重新返回边界、存在性、可读性及请求时经 `filesystem` 得到的摘要结果 | 边界变化、摘要不匹配、路径消失或版本不兼容均失败；核验不修改资源 |
| 记录来源 | 定位结果与调用方上下文 | 可审计的来源记录：声明文件、包身份、根类型、相对路径与契约版本 | 来源不可回溯或声明不符时不返回成功定位 |

```text
resolve_resource(request) -> ResourceLocator | ResourceError
ResourceLocator = {
  contract_version,
  owner: { kind, name, version },
  resource_key,
  resource_contract_version,
  root_kind: "source" | "installed",
  real_path,
  relative_path,
  resolution_basis
}
// 任何路径逃逸、未声明资源、候选冲突或版本不兼容都不得返回可用于读取的成功定位。
```

### 解析规则与诊断不变量

- **精确身份**：`kind + name` 在同一安装环境内必须唯一；重复包身份返回 `PACKAGE_IDENTITY_CONFLICT`。精确解析要求资源键在所属包的公开声明中唯一，重复声明返回 `RESOURCE_DECLARATION_CONFLICT`。
- **按名解析**：仅在请求允许候选范围时按逻辑名或能力名查找；若多个包或同包多个版本提供候选，返回 `RESOURCE_AMBIGUOUS` 并列出全部候选，不静默择优。
- **声明与存在分离**：声明不存在返回 `RESOURCE_NOT_DECLARED`；声明存在但路径缺失返回 `RESOURCE_MISSING`；路径存在但不在声明归属内返回 `RESOURCE_OUTSIDE_OWNER`；软链解析后逃出根返回 `RESOURCE_SYMLINK_ESCAPE`；不可读返回 `RESOURCE_UNREADABLE`。
- **版本独立**：包发行版本、清单格式、资源公开契约与资源数据格式分别核对；版本范围不重叠、格式未知或声明版本缺失分别报告 `RESOURCE_CONTRACT_INCOMPATIBLE`、`RESOURCE_FORMAT_UNSUPPORTED`、`DECLARATION_VERSION_MISSING`，不得用较高包版本自动放行。
- **路径与摘要**：`real_path` 必须同时位于所属包目录和传入根目录内；相对路径不包含 `..` 逃逸；若调用方要求摘要，必须通过 `common/filesystem` 计算并返回实际值，不缓存为未经验证的“可信”值。
- **无副作用**：解析、列举和核验均为只读；失败不删除文件、不移动资源、不修复声明、不触发安装。

## 对消费者与领域边界的供给

| 消费方 | Resources 提供 | Resources 明确不提供 |
| --- | --- | --- |
| Federation | 按公开声明定位其所需公开资源，并核对资源归属、版本与边界 | 不提供工作区、文档根或运行目录定位（由 `workspace`/`config` 提供），不解析联邦清单或拓扑 |
| 领域包与分发工具 | 公开资源的稳定逻辑定位、来源与缺失/歧义诊断，供模板、Schema、规则或工具制品读取 | 不解释资源内容，不替代领域格式校验，不决定文件是否应被安装或升级 |
| CLI 与命令提供方 | 提供方可通过自身公开契约调用资源定位；CLI 不因发现命令而扫描资源目录 | 不向 CLI 暴露私有实现，不把资源存在当作命令已安装 |

消费者在实际调用时必须在自己的清单中声明对 `resources` 的直接依赖；`resources` 不反向依赖任何领域包或 Agent 基础包。

## 依赖与独立升级验收条件

### 依赖边界

- **直接运行依赖**：`common/filesystem`。不依赖 `workspace`、`config`、`cli`、`markdown`、`git` 或领域包。
- **反向边界**：通用基础不得依赖本包；`workspace`、`config`、`cli` 不得因资源存在而被本包隐式加载；Federation 等消费方按需声明直接依赖。
- **版本分层**：包发行版本、清单格式、资源契约版本、资源数据格式与定位结果格式分别管理。
- **与 Federation / Indexing 的边界**：Federation 可经本包按公开声明定位资源，但工作区、文档根和运行目录定位仍由 `workspace`/`config` 提供；本包不解析联邦清单。Indexing 的文件快照基础操作使用 `common/filesystem`，有效正文区域与章节边界解析使用 `common/markdown`，不依赖本包。

### 独立升级验收条件

- **身份与版本**：`manifest.yaml` 唯一标识 `kind + name` 和发行版本；资源声明、资源契约与定位结果版本可解析。
- **依赖与无环**：直接依赖仅 `common/filesystem`；源码树、安装树和启用能力闭包均无环，无隐藏导入。
- **公开边界**：只暴露公开声明和 `contracts/` 导出；不读取其他包 `src/`、私有配置或未声明文件，不通过根外扫描拼出资源清单。
- **最小隔离安装**：仅安装 `resources` 与 `filesystem` 即可在源码树和隔离安装树解析公开资源；不要求安装 `workspace`、`config` 或 CLI。
- **冲突与缺失**：重名包、重复资源键、多候选按名查找、未声明、文件缺失、软链逃逸和不可读均给出稳定诊断，不静默覆盖或选用第一个候选。
- **契约兼容**：资源命名、解析顺序、归属检查或版本语义变化须升级公开契约；不兼容声明必须在消费前阻断，不能降级为未验证读取。
- **消费者回归**：在隔离安装中用 Federation 与一个非命令领域包验证公开资源定位、源码/安装树一致性、版本范围与缺失诊断；升级须回归 `filesystem` 的兼容版本。
- **可复现与恢复**：固定根、清单与夹具得到确定性 `ResourceLocator` 和诊断顺序；失败只返回错误，不修改安装树，不留下临时文件或伪成功结果。

## 相关入口

- 兄弟包：[Workspace](../workspace/README.md) · [Config](../config/README.md) · [CLI](../cli/README.md)
- 总体架构与依赖方向：[Agent 模块化架构设计](../../../../../DESIGN.md)
- 文档与入口体例：[Markdown 文档规范](../../../writing/contracts/documents/markdown.md)
