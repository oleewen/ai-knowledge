# knowledge/ontology/model

> **定位**：知识本体 **Model 独立发布包**的目标态说明（当前分支处于设计阶段）。Model 定义通用元本体（meta-model）、知识库元本体（definitions/knowledge-model/schema.json 为机器规则真源）、领域增量扩展，以及实体、批次、图与扩展的公开契约；它不承担计算、持久化与查询实现。当前已落地文件列在下方“当前已落地”目录树中；目标态未落地目录与文件只以代码字体/文本标注，不伪造可点击链接。

## 只读候选预览

[候选声明](schemas/definitions.json)只用于 `preview(snapshot)` 和 CLI 的 `definitions` 子命令，现行模型不变。后续校验和重建应显式传入 `validation: "full"`。行格式为 `{type, local_id, host?, relations?, attributes?}`。省略模式时，任何行带属性或企业、业务行声明宿主或非空关系，都会启动整批完整校验。其余输入沿用原身份预览，不能作为完整验收依据。历史数组 `previous` 按自身声明识别。

最小 BS 只须登记主责组织、目标、服务边界和相邻企业父库标识。可选的 `library` 是单个逻辑库标识，不能跨方案重复。父库标识由调用方核实，预览不读取联邦清单。

```json
{"model":"definitions-1","validation":"full","definitions":[
  {"type":"BS","local_id":"BS-A","attributes":{
    "owner":"订单部","goal":"完成交付","boundary":"订单","enterprise_parent":"集团"
  }}
]}
```

建库无需预填能力分配。已有 EC 后，最小分配示例如下。

```json
{"model":"definitions-1","validation":"full","definitions":[
  {"type":"EC","local_id":"EC-A"},
  {"type":"BS","local_id":"BS-A","attributes":{
    "owner":"订单部","goal":"完成交付","boundary":"订单","enterprise_parent":"集团",
    "allocations":[{"capability":"EC-A","role":"primary","scope":"订单",
                    "organization":"订单部","customer":"顾客","requirements":"交付"}]
  }}
]}
```

- `team` 为实际承接组，`stage` 引用内嵌阶段，如 `VS-A/VSS-X`。未核实时省略。仅对已知阶段按 EC、阶段和范围检查主责唯一性。协同与指定消费分别用 `collaborator` 和 `consumer`。BS 的 `actual_use` 仅汇总可见 BP、ACT 的 `usage` 证据，未知返回 `null`。
- 业务层行以唯一 BS 为 `host`，沿用全局 ID。关系值为完整身份数组。BSD 根用 `domain` 引用 BD，子节点沿 `parent` 继承。EC、DC 的 `domain` 可省略。跨方案可直接引用 BO，也可在接收端用 `handles` 承接 BE。
- VS 的 `stages`、BP 的 `steps` 和 BP、ACT、BR 的 `extensions` 均用稳定局部 ID。EP 的 `bindings` 须覆盖 BI 的全部维度。跨方案时声明来源 BS（`source`），跨契约时另给 `source_identity` 和来源维度到目标维度的 `mapping`。按序组合沿用 `matches` 顺序，互斥多命中须另行裁决。

### 系统与应用快照

将下面的 JSON 送入 `knowledge_ontology.py schema definitions` 的标准输入，或调用 `modules.knowledge.ontology.model.src.definitions.preview(snapshot)`。示例是已建联的单体。每个 SYS、APP 各代表一个逻辑库，可用 `attributes.library` 补充唯一库名。所有关系值都是完整身份数组。

```json
{"model":"definitions-1","validation":"full","definitions":[
  {"type":"BS","local_id":"BS-A","attributes":{"owner":"订单部","goal":"交付","boundary":"订单","enterprise_parent":"集团"}},
  {"type":"PL","local_id":"PL-A","host":"BS-A"},
  {"type":"SYS","local_id":"SYS-A","host":"BS-A"},
  {"type":"PD","local_id":"PD-A","host":"SYS-A","relations":{"line":["PL-A"]}},
  {"type":"FT","local_id":"FT-A","host":"PD-A"},
  {"type":"UC","local_id":"UC-A","host":"FT-A","relations":{"uses":["AC-A"]}},
  {"type":"BC","local_id":"BC-A","host":"SYS-A"},
  {"type":"APP","local_id":"APP-A","host":"SYS-A"},
  {"type":"MS","local_id":"MS-A","host":"APP-A","relations":{"context":["BC-A"]}},
  {"type":"AC","local_id":"AC-A","host":"APP-A/MS-A"},
  {"type":"AS","local_id":"AS-A","host":"APP-A/MS-A","relations":{"implements_to":["AC-A"]}},
  {"type":"API","local_id":"API-A","host":"APP-A/MS-A",
   "relations":{"maps_to":["UC-A"],"implements_to":["APP-A/MS-A/AS-A"]}}
]}
```

- FT 由 PD 管理，可选 `module` 指向同产品 PM。UC 的 `authorized_roles` 只汇总可见 SYS 的 `attributes.permissions` 条目，如 `{"case":"UC-A","role":"RR-A"}`。相同 SC 不产生 UC 与 AC 的关系，接口映射不授权。
- 每个 APP 至少一个 MS。技术 MS 用 `attributes.exemption` 说明免映射理由，其接口可省略 UC。跨服务调用单列为 AS 的 `calls`。省略 APP 的宿主表示未建联，只能登记本地 APP、MS 和有 `attributes.evidence` 的实现，不能声明上游承接。
- DD 通过 `objects` 维护数字化 BO 的主数据域。业务 ENT 通过 `aggregate` 和 AGG 的 `object` 继承，改用其他 `domain` 须给出 `attributes.exception`。EVT 用 `direct` 和 `partial` 区分与 BE 的对应程度。
- 表写作 DS 的 `attributes.subtype` 值 `TBL`。同一结构的物理分片合填 `attributes.shards`，同一应用、同一存储下不可重复。无业务映射时给出 `attributes.reason`。AS 的 `reads`、`writes` 止于 DS。可见 DS 的 `store_ref` 与 `carries` 共同派生 DB 到 ENT 的承载边，不能推断字段读写。MW 以 `attributes.platform` 标识平台，使用 `stores` 绑定 DB。
- 调用方负责核实库清单、证据和分片归属。先校验全量，再按 `visible` 过滤证据与反向关系。完整多服务、宽表和跨库反例见[候选验收测试](tests/test_delivery.py)。

## 目标与边界

- **职责**：提供模型读取/核对、模型组合与命名空间合并、领域扩展约束、标准实体批次与内存批次契约、公开数据格式与轻量类型、可复现派生产物生成。
- **不负责**：不执行 SHACL/OWL-RL 推理与图构建（归 `engine`）、不持久化 SQLite（归 `storage`）、不实现查询过滤/排序（归 `query`）、不提供命令入口（归 `cli`）、不解析联邦清单（归 `federation`，Model 只消费已解析的标准批次）。不反向依赖 Skill 或 `agent/dev/`。
- **唯一真源**：知识库元本体的机器规则真源为 `definitions/knowledge-model/schema.json`（目标态；当前对应文件见 `schemas/schema.json` 与 `schemas/schema.schema.json`）。`definitions/` 以及与通用元本体相关的目标态文件当前尚未落地，仅在本页以文本说明。

## 三层模型与合并规则

| 层级 | 定位 | 版本/摘要 | 约束 |
| --- | --- | --- | --- |
| **通用元本体（meta-model）** | 定义本体语言无关或跨领域复用的元概念：类、属性、关系、约束、基数、身份、推理与生成配置 | 独立模型版本与 SHA-256；目标态归属 `meta-model/`（未落地） | 只定义通用结构；不写具体知识库实体类型；目标态用 Markdown + JSON Schema 说明 |
| **知识库元本体（knowledge-model）** | 定义 ai-knowledge 的知识类型、五视角、四层、关系动词、基数、约束、身份与推理规则 | 独立模型版本与 SHA-256；机器真源为 `definitions/knowledge-model/schema.json`（目标态，未落地） | 分类目录维护语义与示例；领域不得改写或覆盖此层定义 |
| **领域增量扩展** | 针对单一领域的补充：新增命名空间、已有类型追加可选属性、需要必填属性时新增子类型、**领域类与领域关系**、约束 | 每个领域扩展独立 ID、版本与所依赖上游的版本/SHA-256 | 仅允许增量扩展；已有类型只追加可选属性；必填扩展必须使用子类型；不得覆盖上游；拒绝无界或循环扩展；多领域按命名空间合并；领域类/关系由领域 schema 声明，不进元本体 |

**合并与校验规则**：

1. 按命名空间合并多个领域模型，不按文件顺序覆盖。
2. 核对每个模型与扩展的 ID、版本与 SHA-256；摘要基于原始字节，换行差异也算失配，不自动归一化或改写文件。
3. 拒绝覆盖已有定义（同名 ID/命名空间重复定义、重新声明必填字段、改写上游约束）。
4. 拒绝扩展循环、重复依赖、版本范围不满足与摘要失配；校验失败不产生部分生效模型。
5. 领域模型必须声明对知识库元本体的 `extends`（ID、版本、SHA-256）；知识库元本体再声明对通用元本体的继承关系。输出生效模型快照时携带所有层级的版本与摘要，供 `engine`、`storage`、`query`、`cli` 统一核对。
6. 记录未来支持多种本体语言与模型体系的演进方向；当前以 JSON Schema/JSON 模型为机器格式，后续通过公开模型契约与格式版本演进而非隐式改写。
7. **领域类与领域关系**：元本体只收通用类型与通用关系（当前 6 对）。业务专属类型（如收费单、结算单）与业务动词（如 `settles_to`）由领域 schema 声明：类写在 `classes` 并以 `meta:<类型>` 指向元本体类型；关系写在 `properties.relations` 并同时给出 `domain`/`range` 或 `deferral`，且不得与元本体 verb/reverse 重名。详见[关系模型](contracts/relations.md#领域扩展关系)。

## 当前已落地文件与目标态文件级目录树

### 当前已落地（本分支真实存在）

| 路径 | 职责 |
| --- | --- |
| [README.md](README.md) | 本包目标态说明、契约导航、版本与验收 |
| [manifest.yaml](manifest.yaml) | 包身份、版本、公开导出项与分发范围 |
| [schemas/schema.json](schemas/schema.json) | 当前知识库本体 v2 机器规则真源：类型、关系、约束、基数、身份、推理配置、能力与构建配置 |
| [schemas/schema.schema.json](schemas/schema.schema.json) | 上述 `schema.json` 的 JSON Schema 校验规则 |
| [templates/schema-template.json](templates/schema-template.json) | 领域扩展初始化模板（`extends` 指向知识库元本体并携带期望 SHA-256） |
| [src/loader.py](src/loader.py) | `load_model(path, expected_sha256)`：按原始字节核对 SHA-256 后解析模型；失配或不可解析即拒绝 |
| [generated/capabilities.json](generated/capabilities.json) | 可重建派生产物：SPARQL 支持/不支持项与限制 |
| [generated/profile.schema.json](generated/profile.schema.json) | 可重建派生产物：由机器规则派生的 Profile JSON Schema |
| [generated/vocabulary.ttl](generated/vocabulary.ttl) | 可重建派生产物：RDF 词汇表 |
| [generated/shapes.ttl](generated/shapes.ttl) | 可重建派生产物：SHACL 形状 |
| [contracts/governance.md](contracts/governance.md) | 四层职责、首次定义层与事实所有权治理规则 |
| [contracts/relations.md](contracts/relations.md) | 关系动词、允许边、反向同步、例外与废弃字段 |
| [contracts/glossary.md](contracts/glossary.md) | 实体术语、缩写登记与人类可读解释 |
| [contracts/principles.md](contracts/principles.md) | 知识库原则（KP-*） |

### 目标态文件级目录树（标注 `[目标/未落地]`；仍保持与现有 `manifest.yaml`/`schemas/schema.json` 事实一致）

```text
agent/modules/knowledge/ontology/model/
├── README.md                              # 本包目标态说明、契约导航与独立验收
├── manifest.yaml                          # 包身份、版本、公开导出、分发范围
├── meta-model/                            # [目标/未落地] 通用元本体
│   ├── README.md                          # [目标/未落地] 通用元本体文档入口
│   └── *.schema.json                      # [目标/未落地] 通用元本体 JSON Schema
├── definitions/                           # [目标/未落地] 知识库元本体定义
│   └── knowledge-model/                   # [目标/未落地] 知识库元本体规则与分类说明
│       ├── schema.json                    # [目标/未落地] 知识库元本体机器规则真源
│       └── ...                            # [目标/未落地] 分类语义与示例
├── schemas/                               # 现行机器规则与结构校验
│   ├── schema.json                        # 当前 v2 机器规则（与目标 definitions 对齐前的现行真源）
│   ├── schema.schema.json                 # schema.json 的 JSON Schema 结构约束
│   └── ...                                # [目标/未落地] 扩展/批次相关结构校验
├── templates/                             # 领域扩展初始化资源
│   └── schema-template.json               # 领域扩展初始化模板
├── contracts/                             # 治理约定与公开数据契约
│   ├── governance.md                      # 治理规则（唯一真源）
│   ├── relations.md                       # 关系规则（唯一真源）
│   ├── glossary.md                        # 术语与实体缩写
│   ├── principles.md                      # 知识原则 KP-*
│   ├── entity/                            # [目标/未落地] 实体纵向契约
│   │   ├── *.md                           # [目标/未落地] 实体语义、字段与约束
│   │   ├── *.schema.json                  # [目标/未落地] 实体 JSON Schema
│   │   └── *.py                           # [目标/未落地] 轻量 Python 类型
│   ├── batch/                             # [目标/未落地] 批次纵向契约
│   │   ├── *.md                           # [目标/未落地] 内存批次与标准目录约定
│   │   ├── *.schema.json                  # [目标/未落地] manifest.json / models.json 等 Schema
│   │   └── *.py                           # [目标/未落地] 批次轻量类型
│   ├── graph/                             # [目标/未落地] 图纵向契约
│   │   ├── *.md                           # [目标/未落地] 节点、边、来源与图语义
│   │   ├── *.schema.json                  # [目标/未落地] 图数据 Schema
│   │   └── *.py                           # [目标/未落地] 图轻量类型
│   ├── extension/                         # [目标/未落地] 扩展纵向契约
│   │   ├── *.md                           # [目标/未落地] 命名空间、增量扩展、冲突与循环规则
│   │   ├── *.schema.json                  # [目标/未落地] 领域扩展 Schema
│   │   └── *.py                           # [目标/未落地] 扩展轻量类型
│   └── tests/                             # [目标/未落地] 契约一致性测试
├── src/                                   # 模型加载与摘要核验
│   └── loader.py                          # load_model(path, expected_sha256) 原始字节摘要核对
├── generated/                             # 可重建派生产物（不手改）
│   ├── capabilities.json                  # SPARQL 能力与限制
│   ├── profile.schema.json                # 派生 Profile JSON Schema
│   ├── vocabulary.ttl                     # RDF 词汇表
│   └── shapes.ttl                         # SHACL 形状
└── tests/                                 # [目标/未落地] 包内单元与契约一致性测试
```

> 说明：当前 `schemas/schema.json` 已承载知识库本体规则；目标态的 `definitions/knowledge-model/schema.json` 是后续归类后的机器规则真源。迁移前以现行 `schemas/schema.json` 及 `manifest.yaml` 导出为准，二者不得并存为冲突真源。

## 公开输入输出

| 能力 | 输入 | 输出 / 失败语义 |
| --- | --- | --- |
| 模型读取与核对 | 模型文件路径 + 期望 SHA-256 | 解析后的模型对象；原始字节摘要失配、空摘要、不可读或不可解析时抛 `ModelIntegrityError`，不修改文件、不自动迁移版本 |
| 模型组合（目标态） | 通用元本体 + 知识库元本体 + 多个领域扩展（各自 ID/版本/SHA-256 与命名空间） | 生效模型快照（含来源模型 ID、版本、摘要、扩展链）；覆盖、版本/摘要失配、重复定义或循环时拒绝并报告，不输出部分生效模型 |
| 领域扩展校验 | 领域模型 + 上游知识库元本体（可选通用元本体） | 合规/拒绝结果与逐项错误；只读，不写领域文件 |
| 派生产物生成 | 机器规则模型 + 输出目录 | 可复现的 `vocabulary.ttl`、`shapes.ttl`、`profile.schema.json`、`capabilities.json`；记录源摘要、生成器版本与构建标识 |
| 标准输入目录（跨包消费） | 目录含 `manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl`，可选 `contents.jsonl` | 保留完整身份、关系、内容、来源与覆盖范围；缺失/不可读/版本或摘要失配明确报告 |
| 内存批次（跨包消费） | 内存中的标准实体、关系、来源、可选内容、模型引用与覆盖信息 | 与标准目录批次语义一致；不落盘，不改变外部文件 |

- **合并/扩展规则**：字段级扩展中，已有类型只追加可选属性；必填扩展必须定义子类型，不得给已有类型追加必填属性。领域扩展按命名空间合并，核对 ID、版本与 SHA-256；拒绝覆盖与循环。
- **标准批次内容**：`manifest.json` 描述批次身份、格式版本、覆盖范围、模型引用与摘要；`models.json` 描述所用模型及扩展；`entities.jsonl` 每行一个实体；`sources.jsonl` 每行来源；`contents.jsonl` 可选，每行正文内容。批次必须保留完整身份、关系、内容、来源与覆盖，不因内存/目录载体不同而丢失语义。

## 版本管理

模型、清单格式、公开契约、数据格式与包版本各自独立管理，不能互相替代：

| 对象 | 管理方式 | 兼容判定 |
| --- | --- | --- |
| 包版本 | `manifest.yaml` 的 `version`（当前 `2026.1219.1`，`contract` 为 `1.1.0`）；模块 `name` 为 `knowledge/ontology/model` | 包升级按自身版本与直接依赖范围判定 |
| 清单格式 | `manifest.yaml` 的结构代际（由 Packaging 契约约束） | 与包版本、模型版本分开 |
| 模型版本 | 各层本体（通用元本体 / 知识库元本体 / 领域扩展）分别声明 `version` 与所在模型的 SHA-256；当前 `schema.json` 为 `2.0.0` | 消费者按模型 ID、版本、SHA-256 固定快照 |
| 公开契约家族 | `contracts/{entity,batch,graph,extension}` 按族维护契约版本/兼容范围 | 每个契约族独立演进，变更须检查消费者 |
| 数据格式 | 模型/批次数据格式版本与标准批次 `manifest.json` 中的版本 | 解析前核对；不兼容时明确拒绝，不静默转换 |
| 派生产物 | `generated/*` 记录 `source_hash`、`generator_version`、`build_id`（由源模型摘要与生成器版本确定） | 同源摘要 + 同生成器版本应可复现；源变化即重建 |

## 独立升级验收条件

1. **身份与完整性**：`manifest.yaml` 可解析，包名/版本唯一；`load_model` 对正确摘要通过、错误摘要（含换行差异）拒绝；模型与结构 Schema 均通过校验。
2. **分层与版本**：通用元本体、知识库元本体、领域扩展各自拥有独立版本与 SHA-256；领域扩展能声明并核对上游 ID/版本/摘要；清单格式、公开契约与数据格式版本可独立判定。
3. **扩展与合并**：领域只做增量扩展；已有类型只追加可选属性；必填扩展使用子类型；按命名空间合并多个领域时，重复定义、覆盖、版本/摘要失配、扩展循环与非法属性/关系均被拒绝且报告原因。
4. **批次契约**：支持内存批次与标准目录两种载体；标准目录覆盖 `manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl` 与可选 `contents.jsonl`；完整身份、关系、内容、来源与覆盖范围在两种载体中一致保留。
5. **契约与类型**：`contracts/` 按 entity/batch/graph/extension 纵向组织 Markdown、JSON Schema、轻量 Python 类型与一致性测试；公开类型只表达数据契约，不引入对 Engine/Storage/Query 的内部依赖。
6. **派生产物可复现**：按源模型重新生成 `generated/` 产物，结果记录源摘要与生成器版本，且与源模型一致；不手工修改生成物。
7. **最小隔离安装**：仅安装 `model` 与其声明的直接依赖即可完成模型读取、核对、扩展校验与派生产物检查；不要求安装 Engine、Storage、Query、CLI 或 Skill；无私有跨包引用。
8. **升级与恢复**：升级校验拒绝摘要/版本失配、覆盖与循环；失败不写半成品、不覆盖既有有效模型；领域模型与消费者回归通过后方可更新生效快照。
9. **未来演进**：明确记录多本体语言与多模型体系的演进方向；新增格式经独立版本与公开契约引入，保持现有模型/批次消费者可判定兼容性。

## 相关入口

- Ontology 组级架构、依赖矩阵与分级安装：[../README.md](../README.md)
- 知识模块入口：[../../README.md](../../README.md)
- Model 公开清单：[manifest.yaml](manifest.yaml)
- 机器规则真源与结构校验：[schemas/schema.json](schemas/schema.json)、[schemas/schema.schema.json](schemas/schema.schema.json)
- 领域初始化模板：[templates/schema-template.json](templates/schema-template.json)
- 契约导航：[治理规则](contracts/governance.md)、[关系模型](contracts/relations.md)、[术语表](contracts/glossary.md)、[知识原则](contracts/principles.md)
