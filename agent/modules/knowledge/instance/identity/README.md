# identity · 实例身份（目标态）

> **定位**：依赖 Ontology Model 的身份规则，构造、解析与核验限定身份；按已核实的宿主链消歧（APP/MS/API 等）。不依赖图引擎与存储后端。

## 文件级目标目录树

```text
agent/modules/knowledge/instance/identity/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── rules/           # 身份规则适配（来自 Model 契约的只读投影）
├── resolve/         # 局部 ID + 宿主链 → 限定身份
├── disambiguate/    # 同名实体消歧与歧义诊断
├── catalog/         # 内存 Catalog（由消费方填充，报告查重覆盖范围）
└── tests/           # 宿主链、同名、缺宿主、命名空间扩展与路径无关性
```

## 公开输入输出

- 输入：文档 `id`（完整身份）、文件名局部 ID、实体类型/命名空间、消费方提供的内存 Catalog、宿主链与已核实关系。
- 输出：限定身份（含完整身份与局部 ID 映射）、歧义/缺失宿主/覆盖不足诊断；缺宿主不得猜归属，禁止从路径推断归属。
- 版本：身份规则版本随 Model 契约管理；本包版本独立；破坏性规则变更走显式新版本。

## 依赖与独立升级验收

- 仅依赖 `knowledge/ontology/model` 身份规则公开契约；不依赖 Engine/Storage/Query/Federation/Skill/`dev/`。
- 验收：文档 `id` 保留完整身份、文件名使用局部身份；同名实体在已核实宿主链下可消歧，缺宿主报告歧义；内存 Catalog 明确查重覆盖；无需安装图引擎即可解析。
- 可点击链接只指向现存文件（如 `../contracts/identity.md`）。
