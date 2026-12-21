# 知识本体模块组

> **定位**：知识本体（Ontology）5 个独立发布包的组级入口。本页维护目标态总体架构、职责分工、交接契约、依赖矩阵与分级安装组合；各包的文件级目录树、公开接口与独立升级验收由对应包 README 维护。本组目标为 5 个独立包，其中 `model` 已有目标态包说明，`engine`、`storage`、`query`、`cli` 的目标 README 设计文档已落盘、运行实现尚未迁移，下文未落地路径仅用代码字体或文本标注，不生成可点击链接。

## 整体架构

Ontology 将“模型约束”作为唯一事实源，计算、持久化、查询和命令入口依次构建在其上，不反向侵入模型层：

```text
        领域模型 / 领域扩展
                │  增量扩展、命名空间合并、ID/版本/SHA-256 核对
                ▼
        ontology/model  ◀──────────────┐
                │ 公开模型与批次契约      │
      ┌─────────┼─────────┐            │
      ▼         ▼         ▼            │
   engine    storage    query           │
      │         ▲         │            │
      │ 只读接口 └─────────┘            │
      ▼                               │
            cli  ──────────────────────┘
   （按命令编排 engine/storage/query 公开能力）

部署 / 研发依赖（非运行调用）：Foundation 提供文件、摘要与 CLI 支撑；
外部安装、校验、发行与技能编排通过公开契约或标准批次消费本组。
```

- **单向依赖**：`engine → model`；`storage → model`；`query → model + storage`（只读接口）；`cli` 按命令编排 `model`、`engine`、`storage`、`query` 的公开能力。任何包不得访问其他包私有实现。
- **交付物边界**：标准批次（`manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl`、可选 `contents.jsonl`）是跨包/跨库交换契约。仅消费标准批次不要求安装生成方；若调用解析/校验/构建实现，则按实际调用声明并安装对应提供方。
- **无运行环**：Ontology 不反向依赖 Skill；Engine 不依赖 Storage；Storage 不依赖 Engine 或 Query；Query 不依赖 Engine；CLI 不承载领域实现或规则真源。
- **模型唯一性**：运行时各消费者加载同一所选模型快照，核对加载路径、模型身份、版本与 SHA-256；领域只做增量扩展，不改写上游定义。

## 5 个独立包与职责分工

| 包 | 目标态职责 | 主要公开契约 / 产出 | 明确不做 | 目标 README |
| --- | --- | --- | --- | --- |
| `model/` | 定义通用元本体、知识库元本体、领域增量扩展；按命名空间合并多领域模型；管理实体/批次/图/扩展契约、格式版本与派生产物 | 模型 schema、结构校验 Schema、领域模板、治理/关系/术语/原则契约、标准批次与内存批次契约、可复现派生产物、`load_model` | 不执行业务图计算、不持久化 SQLite、不提供查询服务、不编排 CLI | [model/README.md](model/README.md) |
| `engine/` | 按公开模型契约组合模型快照，提供生成、图构建、校验、推理、溯源与流水线；先对断言图做 SHACL 校验，再执行 OWL-RL，记录不可约前提与来源并复核闭包 | 校验报告、图构建结果、推理与溯源结果、模型组合与流水线接口；按需发布可复现派生产物并记录源摘要与生成器版本 | 不拥有模型规则真源、不替代 Storage 做长期持久化、不定义查询结果协议、不直接读取联邦清单 | `agent/modules/knowledge/ontology/engine/README.md`（目标/未落地） |
| `storage/` | 分离读写接口与 SQLite 后端，独立管理存储格式版本；支持 `graph` 与含正文全文索引的 `full` 构建；全量重建通过完整性检查后原子替换，失败保留旧库，预留增量接口 | 读写接口、SQLite 后端、完整性检查、覆盖范围报告、原子替换结果 | 不依赖 Engine、不解析模型规则、不实现查询过滤/排序策略、不暴露私有表结构给跨包调用 | `agent/modules/knowledge/ontology/storage/README.md`（目标/未落地） |
| `query/` | 仅通过 Model 与 Storage 公开只读接口提供实体、遍历、检索、统计、溯源、SPARQL 与统一结果契约；负责过滤与排序 | 查询接口、SPARQL 支持范围与限制、结果/错误契约、覆盖不足报告 | 不依赖 Engine、不写存储、不直接查询私有表结构、不实现 FTS 匹配与评分 | `agent/modules/knowledge/ontology/query/README.md`（目标/未落地） |
| `cli/` | 独立发布，按能力组织命令；高频命令平铺、管理命令分组；实体输入仅接受标准批次；按命令检查可选依赖，编排 Engine 计算与 Storage 持久化 | 命令契约、统一 JSON 输出、命令/输出协议版本（与包版本分离）、依赖缺失报告 | 不承载模型规则、不内嵌领域实现、不依赖 Skill 运行、不绕过公开接口直连私有实现 | `agent/modules/knowledge/ontology/cli/README.md`（目标/未落地） |

## 交接契约

| 交接方 → 消费方 | 契约与内容 | 约束与失败语义 |
| --- | --- | --- |
| 领域模型 → `model` | 领域增量扩展声明：命名空间、对上游模型的 ID/版本/SHA-256 引用、新增可选属性或必填子类型、允许关系与约束 | 只允许增量扩展；已有类型只追加可选属性，必填扩展必须使用子类型；严禁覆盖上游定义；按命名空间合并多领域时拒绝重复 ID/命名空间冲突、版本不匹配、摘要失配与扩展循环 |
| `model` → `engine` | 公开模型契约、生效模型快照、扩展属性/关系定义、格式与契约版本 | `engine` 仅依赖 `model` 公开契约；模型快照固定后不可在单次流水线中漂移；校验失败按统一退出码与报告返回，不写部分结果 |
| `model` → `storage` | 模型身份、图/身份/约束相关公开契约与存储所需枚举 | `storage` 依赖 `model` 公开契约并独立管理存储格式版本；不消费 Engine 私有结构 |
| `model + storage` → `query` | Model 公开语义契约 + Storage 公开只读接口（图读取、FTS 匹配与评分、完整性/覆盖范围） | Query 负责过滤与排序；严禁直接依赖私有表结构；Storage 未覆盖或不可读时结果明确标注范围，不伪造完整结论 |
| Federation → 标准批次 → Ontology | Federation 已解析的引用、来源、未解析项与覆盖范围，随标准批次进入 | 沿用“消费库 ID + 实体完整身份”的判重范围；验证多库消费同一权威实体；图谱构建器禁止另行解析联邦清单 |
| 标准批次 → `engine` / `storage` / `query` / `cli` | 目录包含 `manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl` 与可选 `contents.jsonl`；同时支持内存批次 | 批次保留完整身份、关系、内容、来源与覆盖范围；缺失、不可读或摘要/版本失配须报告，不得把局部结果当全量基线 |
| 外部技能（如 `kn-ontology`）→ `cli` / `engine` | 通过公开命令或公开契约编排本体校验、生成、构建与查询 | CLI 可脱离 Skill 独立运行；Skill 不复制领域实现；仅按声明依赖与启用能力安装 |

## 单库领域 schema 门禁

- 传入 `--docs-dir <单库>` 时按单一领域本体处理：文档根必须有 `ontology/schema.json`（`cli/__init__.py`、`cli/scripts/validate.py`、`engine/cli/main.py` 三个单库入口的配置都带 `domain_gate`）。
- 缺失时不自动创建空 schema：`validate` / `build` 返回 `NOT_RUN`（退出 2）并提示 `schema init`。不传 `--docs-dir` 的四层仓库布局不做该门禁。
- 领域 schema 的 `classes` 声明领域类（`hierarchy` 为元本体层级，`subClassOf` 写 `meta:<类型>` 或元本体命名空间前缀），`properties.relations` 声明领域关系（`verb`/`reverse` 加 `domain`/`range` 或 `deferral`）；领域类/关系不得与元本体重名。
- 领域实体：`type` 为领域类 id，`hierarchy` 须等于该类声明的元层级；领域关系按其 `domain`/`range` 派生允许边，反向按 `reverse` 生成。`knowledge_validation` 与 `engine` 两条校验路径均按此消费。

## 依赖矩阵

> 方向为“消费方 → 提供方”。表中只表达运行依赖与公开交付物消费；研发/测试设施（`agent/dev/`）不进入正式运行闭包。Core Foundation 为本组提供通用文件、摘要、Markdown 与 CLI 支撑，具体按包的实际调用声明直接依赖。

| 消费方 | 运行依赖（`-->`） | 仅消费公开交付物（`-.->`） | 明确不依赖 |
| --- | --- | --- | --- |
| `model` | Core Foundation 公共能力（按实际调用声明，如文件/摘要） | — | 不依赖 `engine`、`storage`、`query`、`cli`、Skill 或 `dev/` |
| `engine` | `model` 公开契约；按实际调用声明 Core Foundation 公共能力 | 仅消费标准批次数据格式（不因此安装 Instance/Federation 生成方） | 不依赖 `storage`、`query`、`cli`、Skill 或 `dev/` |
| `storage` | `model` 公开契约；按实际调用声明 Core Foundation 公共能力 | 消费标准批次数据格式 | 不依赖 `engine`、`query`、`cli`、Skill 或 `dev/` |
| `query` | `model` 公开契约、`storage` 公开只读接口；按实际调用声明 Core Foundation 公共能力 | 消费查询所需存储结果/覆盖清单 | 不依赖 `engine`、`cli`、Skill 或 `dev/`；不接触 Storage 私有表 |
| `cli` | 按命令按需依赖 `model`、`engine`、`storage`、`query` 公开接口与 Core Foundation CLI 能力 | 消费标准批次目录或命令输出协议 | 不依赖 Skill 运行；不静态依赖全部可选能力；不依赖 `dev/` |
| 外部消费者（Skill / 其他模块） | 仅按实际调用声明 `model`/`engine`/`storage`/`query`/`cli` 中对应包 | 仅读取标准批次时无需安装生成方 | 不反向进入本组运行闭环；不跨包读取私有实现 |

## 分级安装组合

| 安装级别 | 包含包 | 可完成能力 | 明确不含 / 说明 |
| --- | --- | --- | --- |
| **轻量模型** | `model`（+ 其声明的 Core Foundation 直接依赖） | 读取与核对模型；校验领域增量扩展、命名空间合并、ID/版本/SHA-256 与循环拒绝；生成结构校验/派生产物 | 不含 `engine`、`storage`、`query`、`cli`；**校验无需 Storage/Engine**，足以支持仅做模式定义与模型管理的工作流 |
| **校验与推理（无需 Storage）** | `model` + `engine` | 模型组合、标准批次/内存批次校验、断言图 SHACL 校验、OWL-RL 推理、不可约前提/来源记录与闭包复核 | 不含 `storage`、`query`、`cli`；**校验无需 Storage**（模型校验无需 Engine），校验全程只读，不产生数据库副作用 |
| **图谱构建** | `model` + `engine` + `storage` | 通过 Engine 生成已验证图结果并写入 SQLite `graph` 构建；完整性检查后原子替换；可选后续扩展 `full`（含正文 FTS） | 不含 `query`、`cli`；失败保留旧库 |
| **查询（无需 Engine）** | `model` + `storage` + `query` | 通过 Storage 只读接口执行实体、遍历、检索、统计、溯源、SPARQL 与结果契约查询 | 不含 `engine`、`cli`；Query 不依赖 Engine，只读访问 |
| **CLI 独立使用** | `cli` + 命令所需的最小包集合（校验用 `model`+`engine`；构建用 `model`+`engine`+`storage`；查询用 `model`+`storage`+`query`） | 直接从命令行运行标准批次校验、构建、查询等能力 | 不依赖 Skill 安装；按命令检查可选依赖，缺失时明确报告，不静默替代或自动安装 |
| **完整安装** | `model` + `engine` + `storage` + `query` + `cli` + 各包声明的直接依赖 | 覆盖轻量模型、校验推理、`graph`/`full` 构建、查询与 CLI 全能力 | 仍需按实际能力声明依赖；不把 `agent/dev/` 或 Skill 纳入运行闭包 |

## 独立升级与验收约束

- 每个包至少维护 `README.md`、`manifest.yaml`、`tests/`；文件级目录树必须逐项注释职责，未落地路径只作文本说明。
- 独立升级验收至少覆盖：包身份/版本唯一且可解析；直接依赖完整无环；公开边界成立；包版本、清单格式、公开契约、模型格式与数据格式兼容可判定；最小隔离安装；独立运行与升级及消费者回归；制品可复现；失败可恢复。
- 模型变更：通用元本体、知识库元本体与领域增量各自有版本与摘要；变更须核对下游兼容性；派生产物记录源摘要与生成器版本，可复现重建。
- 领域扩展样本验收：贯通声明、取值、类型与基数校验、入图、存储、查询与溯源；覆盖非法输入（覆盖定义、摘要失配、循环、非法属性/关系）及失败恢复（保留旧库、不写半成品）。
- 校验无需 Storage/Engine（需要推理时才安装 Engine，仍无需 Storage）；查询无需 Engine；CLI 可脱离 Skill 运行。

## 演进方向

通用元本体与知识库元本体分层保持稳定，领域本体只增量扩展。模型存储与交换格式保留对未来多种本体语言与模型体系的演进空间，同时通过公开契约、版本与摘要保持现有消费者可判定兼容性；在演进落地前不新增未验证的入口或隐含依赖。

## 相关入口

- 目标态 Model 包说明：[model/README.md](model/README.md)（已落地）
- 现有 Model 机器规则真源：[model/schemas/schema.json](model/schemas/schema.json)、[model/schemas/schema.schema.json](model/schemas/schema.schema.json)
- 现有 Model 契约：[治理规则](model/contracts/governance.md)、[关系模型](model/contracts/relations.md)、[术语表](model/contracts/glossary.md)、[知识原则](model/contracts/principles.md)
