# Collaboration 协作模块（9 包，目标态）

> **定位**：维护通用协作流程协议：提问、澄清、决策收敛、授权、流程模型、单元推进、轻流程、待办与会话材料隔离。领域提供 Profile 与检查条件，Skill 绑定具体动作与风险。
> **边界**：根目录与 `interaction/`、`workflow/`、`session/` 仅作导航，不单独计数；9 个叶子模块独立发布。现行协议文档位于 [contracts/](contracts/README.md)。

## 独立发布包与依赖矩阵

| 包 | 职责 | 直接依赖 |
| --- | --- | --- |
| `interaction/questioning` | 逐问与分轮批量提问策略、问题格式化与收敛节奏 | 无运行依赖（纯协议） |
| `interaction/clarification` | 意图澄清：目标、范围、缺口与写入路径确认 | `interaction/questioning` |
| `interaction/grilling` | 决策挑战与收敛（写后烤干、深挖与裁决） | `interaction/questioning` |
| `interaction/authorization` | 授权范围、复用、失效、撤回与恢复 | 无运行依赖（纯协议） |
| `workflow/model` | 状态、动作、转换与 Profile 的公共结构；不引入运行引擎 | 无运行依赖 |
| `workflow/cycle` | 单元推进环：澄清→生成→烤干，动作语义、状态转换、暂停/恢复 | `workflow/model`、`interaction/authorization`、`interaction/clarification`、`interaction/grilling` |
| `workflow/light-flow` | 轻流程：参数确认、最短动作序列、失败停点 | `workflow/model`、`interaction/authorization` |
| `session/todo` | 待办生命周期：登记、更新、勾销；Skill 将未闭合事项交给待办 | 无运行依赖（纯协议） |
| `session/artifacts` | 会话材料存放、引用隔离、公开校验器；按需使用 Foundation `common/filesystem` | 可选 `foundation/common/filesystem` |

> 规则方向：`clarification`/`grilling → questioning`；`cycle → model/authorization/clarification/grilling`；`light-flow → model/authorization`。纯协议模块无需 Foundation 运行时；`session/artifacts` 按需依赖 `foundation/common/filesystem`。Handoff 适配开放任务，Collaboration 不解析知识交接字段。

## 文件级目标目录树

```text
agent/modules/core/collaboration/
├── README.md                     # 组导航、边界表、依赖矩阵
├── contracts/                    # 现行协议文档（已落地，不作为独立包）
│   ├── clarify.md                # 意图澄清
│   ├── grilling.md               # 烤干与决策收敛
│   ├── gates.md                  # 文档产出闸门
│   ├── light-flow.md             # 轻流程动作
│   ├── todo.md                   # TODO-LIST 协议
│   ├── unit-cycle.md             # 单元推进环
│   └── documents/                # 文档类会话路径约定
├── interaction/                  # 分组导航（不计数）
│   ├── questioning/              # [1/9] 逐问与分轮批量策略
│   ├── clarification/            # [2/9] 意图澄清
│   ├── grilling/                 # [3/9] 决策挑战与收敛
│   └── authorization/            # [4/9] 授权范围/复用/失效/撤回
├── workflow/                     # 分组导航（不计数）
│   ├── model/                    # [5/9] 状态/动作/转换/Profile 公共结构
│   ├── cycle/                    # [6/9] 单元推进
│   └── light-flow/               # [7/9] 轻流程
└── session/                      # 分组导航（不计数）
    ├── todo/                     # [8/9] 待办生命周期
    └── artifacts/                # [9/9] 会话材料存放与隔离
```

## 语义流程与轻流程走查（同一任务示例）

以「修订一个文档单元」为例：

- **语义流程**（`cycle`）：`clarification` 先确认目标/范围/缺口/写入路径；领域提供事实与结构检查条件后 `authorization` 授予写前 C；生成后 `grilling` 收敛争议并给写后 G；`todo` 承接未闭合事项；暂停/恢复由 `cycle` 状态转换决定，基线与范围变化时 `authorization` 重新判断授权有效性。
- **轻流程**（`light-flow`）：复用 `model` 与 `authorization`，只做参数确认与最短动作序列；领域仍提供检查条件，Skill 绑定专属动作与风险；不引入完整澄清/烤干协议的全套步骤。

## 授权与待办边界

- 授权记录范围、基线、有效期/复用条件和撤回；范围或基线变化时失效旧授权，后续由 `authorization` 重新判定或安全接续。
- `session/todo` 只管理开放待办生命周期；Process 输出的未闭合事项交给 `todo`，不记录决策日志或运行史。
- `session/artifacts` 维护会话材料路径、引用隔离与公开校验器；可点击链接只指向已存在文件，未落地目录用文本说明。

## 验收条件

- 9 个叶子包可分别独立发布与安装；根目录/分组目录不计数；`questioning`、`authorization`、`model`、`todo` 等纯协议模块不依赖 Foundation 运行时。
- 状态/动作/转换引用完整，Profile 兼容可判定；规则以 Markdown（行为语义）、YAML（可枚举规则）、JSON Schema（结构）分层维护。
- 相同任务走查语义流程与轻流程，授权复用/失效/撤回、待办结清与会话隔离均有可核对证据。
- 运行依赖无环；跨模块引用只使用公开契约；`contracts/` 既有文档可升级为包内公开契约但不得复制成运行实现副本。
