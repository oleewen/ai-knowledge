# Instance 实例模块（4 包，目标态）

> **定位**：实例身份、文档表达、标准交换与 CLI；保留标准实体交接契约。4 个独立发布包：`identity`、`document`、`exchange`、`cli`。现有契约位于 [contracts/](contracts/overview.md)。
> **边界**：Instance 核心不依赖 Federation，CLI 直接依赖 Federation；不要求安装 Ontology Engine/Storage/Query，读写实例可只依赖 Model 轻量契约或独立运行。

## 独立包与依赖矩阵

| 包 | 职责 | 直接依赖 |
| --- | --- | --- |
| `identity` | 依据 Ontology Model 身份规则构造、解析、核验限定身份；按已核实宿主链消歧；文档 `id` 完整身份、文件名局部身份 | `knowledge/ontology/model` 公开身份规则；不依赖引擎/碎片存储 |
| `document` | 分离逻辑实体、文档表达与原文快照；OKF/Markdown、视角 Profile、四层布局、局部无损读写与验证 | `identity`、Model 公开契约；按需 Foundation Filesystem（原子替换） |
| `exchange` | 复用 Document 逻辑字段，声明式映射只维护交换差异；单向导出标准实体，预留导入契约 | `document`、Model 契约；不反向依赖 Federation |
| `cli` | 第四独立包：身份解析、文档检查/预览、批次导出与核验入口 | 上述三包公开接口；不依赖 Engine/Storage/Query/CLI 对方实现 |

> 目标链路：Model 发布身份/类型规则 → `identity` 消歧 → `document` 定位/表达/无损写入 → `exchange` 导出标准批次；Federation 消费 `identity` 与 `document` 的公开接口；Instance 禁止反向依赖 Federation。

## 文件级目标目录树

```text
agent/modules/knowledge/instance/
├── README.md                 # 组导航、依赖矩阵、安装组合、交接契约
├── contracts/                # 现有契约（identity/okf/overview/perspective-meta/profile/storage）
├── identity/                 # [1/4] 身份规则、宿主消歧、内存 Catalog
├── document/                 # [2/4] 逻辑实体/文档表达/原文快照
├── exchange/                 # [3/4] 标准实体导出（预留导入）
└── cli/                      # [4/4] 身份/检查/预览/导出/核验入口
```

## 分级安装与边界

- 仅解析实例身份：`identity` + Model 身份规则。
- 读写 Markdown 实例：`identity` + `document`（无需 Ontology Engine/Storage/Query）。
- 导出标准批次：上述 + `exchange`；CLI 可选。
- 核心 Pack 可脱离 CLI 使用；`exchange`、`document` 不依赖 Federation；跨库链接改写由 Federation 规划。
- 点击链接只指向现存契约（例如 [identity.md](contracts/identity.md)、[okf.md](contracts/okf.md)、[profile.md](contracts/profile.md)、[storage.md](contracts/storage.md)）；未落地包 README 用文本。

## 公开交接与验收

- 向 Federation 公开：`identity` 的限定身份解析与消歧、`document` 的实体定位、变更预览与单文件无损写入接口；跨库链接改写由 Federation 规划。
- 向 Archive/Build/Merge/Revise 公开知识章节表达、锚点定位、局部变更预览与无损读写接口；归档语义归 Authoring。
- 独立升级验收：清单/版本唯一，无环依赖；同名消歧；身份与路径分离；读写往返；基线冲突与失败保护；扩展属性保真；批次一致性；兼容 v2 契约与显式迁移；最小隔离安装。
