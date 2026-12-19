# Writing（文档表达与质量，1 包）

[发布清单](manifest.yaml) · [标题与 Profile 检查接口](__init__.py)

> **定位**：Writing 是 Core 下独立的文档能力包，面向文档作者、Skill 作者与维护者，统一提供文档分类、表达规则、Markdown 体例、入口文档职责、Profile 组合与质量校验入口。本页是目标态设计；当前分支只落地 `contracts/`，其余目录均为目标/未落地，只用文本或代码字体标注，不伪造可点击入口。

## 职责边界与发布边界

- **一个发布包**：Writing 只交付 `agent/modules/core/writing` 一个独立发布单元，共用一份 `manifest.yaml` 和一个发布版本；不把 `common/`、`formats/`、`profiles/`、`quality/` 拆成独立包。
- **同一发布包覆盖全链路**：通用表达、A/B/C 文档分类、Markdown 体例、README/AGENTS 入口职责、Profile 组合和质量校验同版发布；消费方按需加载公开资源，不加载整包实现。
- **职责正交**：
  - Writing 维护“怎么写、怎么选体例、怎么组合 Profile、如何做可判定检查”的规则、Schema 与校验入口。
  - Foundation `common/markdown` 维护原始字节解析、frontmatter/代码区排除、正文区间与章节边界；Writing `formats/markdown` 只复用该解析结果做分类映射和格式校验，不复制语法解析器。
  - 知识事实、来源、冲突裁决与写入授权归 Knowledge Authoring 与 Collaboration；Writing 不裁定事实真假，不授予写入权。
  - 推进、重开、暂停、授权复用/失效/撤回与完成门禁归 Collaboration；Writing 只提供检查标准、诊断和质量结果契约。
  - Indexing Navigation 拥有 INDEX 正式模板、导航渲染与可嵌入 README 的导航片段；Indexing Blocks 拥有受管局部的读取、边界核验与区块更新。Writing 只定义 README/AGENTS 等入口文档的职责、体例与模板引用，不代管 INDEX 模板或区块更新。
- **就近维护与合并**：同一规则只在所属能力下维护；常一起阅读和修改的原则、映射、Schema、校验与测试同目录放置，跨格式复用的通用原则放 `common/`，避免分散副本。

## 依赖关系

| 关系 | 公开提供方 | Writing 的使用边界 |
| --- | --- | --- |
| 运行依赖 | Foundation `common/markdown`、`common/resources`、`common/filesystem` | 分别用于 Markdown 语法解析、公开资源定位和只读文件快照；只能使用公开契约/资源，不得绕过导出读取私有实现 |
| 交接依赖 | Collaboration 公开协议 | 消费方按 Collaboration 决定何时调用检查、谁来审查、何时推进或授权；Writing 不反向规定流程状态 |
| 交付物消费 | Knowledge Indexing 的正式模板、导航片段与受管区块契约 | Writing 可引用其公开契约和模板归属说明，不修改、不渲染、不局部更新这些交付物；若实际调用其实现则须单独声明直接运行依赖 |
| 禁止依赖 | Skill、`agent/dev/`、其他领域私有路径 | 模块不得依赖 Skill 或研发目录；Skill 可薄编排并调用 Writing 公开契约，不得复制规则或实现 |

## 目标文件级目录树 [目标/未落地]

> 除 `contracts/` 为当前已落地内容外，其余目录与文件均为目标态，不是现有可点击入口。根 `manifest.yaml` 只有一份，统一声明身份、版本、直接依赖、公开能力、资源与兼容范围。

```text
agent/modules/core/writing/                     # Writing 单包根（1 个发布单元）
├── README.md                                   # 本文件：职责边界、文件级树、依赖、Profile 与升级验收
├── manifest.yaml                               # [目标/未落地] 唯一包清单：身份/版本/依赖/公开资源/兼容范围
├── common/                                     # [目标/未落地] 跨格式可复用的表达规则与检查
│   ├── audience/                               # [目标/未落地] 主读者、信息边界、允许区与受众检查依据
│   │   ├── README.md                           # 规则入口；受众差异只给出契约，不复制领域/Skill Profile
│   │   ├── rules.md                            # 可评审性、角色一致与受众检查语义
│   │   ├── audience.schema.json                # 受众 Profile 的可枚举字段 Schema
│   │   ├── check.py                            # 受众规则的确定性辅助检查
│   │   └── tests/                              # 规则、Schema 与误报/漏报回归
│   ├── structure/                              # [目标/未落地] 渐进披露、层级、MECE 与结构适切性
│   │   ├── README.md                           # 结构原则入口与边界
│   │   ├── rules.md                            # 某类结构何时适用、何时禁止空壳标题
│   │   ├── structure.schema.json               # 结构要求与例外字段
│   │   └── tests/                              # 结构与模板差异回归
│   ├── language/                               # [目标/未落地] 清晰、单意单元、术语一致与表达底线
│   │   ├── README.md                           # 语言职责及其与 revise/事实冲突的分工
│   │   ├── rules.md                            # 简明、措辞与术语引用规则
│   │   └── tests/                              # 反例与误改边界回归
│   ├── simplification/                         # [目标/未落地] 精简、去冗余与不删约束的底线
│   │   ├── README.md                           # simplify 规则入口；现行 [精简写作原则](contracts/simplify.md) 为迁移前真源
│   │   ├── rules.md                            # 结构、简明、真源与强约束保留规则
│   │   ├── simplify.schema.json                # 可配置项与不可覆盖项的边界
│   │   └── tests/                              # 模板骨架、强制验收与命令字面量保留回归
│   └── consistency/                            # [目标/未落地] 术语、引用、锚点与跨材料一致性
│       ├── README.md                           # 一致性范围与跨模块引用边界
│       ├── rules.md                            # 单一真源、链接可达与同义表达的判定
│       ├── consistency.schema.json             # 可枚举检查输入/结果字段
│       └── tests/                              # 重复定义、断链与契约面保护回归
├── formats/                                    # [目标/未落地] 文档类型、格式与体例
│   ├── classification/                         # [目标/未落地] 通用 A/B/C 文档分类
│   │   ├── README.md                           # 先判类再决定 title/H1/MD025 的入口
│   │   ├── rules.yaml                          # A/B/C 可枚举判定与标题策略映射
│   │   ├── classification.schema.json          # 分类结果与例外结构
│   │   ├── classify.py                         # 分类辅助；不做事实或语义判断
│   │   └── tests/                              # 人读入口、机器规约、混合材料判例
│   ├── markdown/                               # [目标/未落地] Markdown 体例与格式校验
│   │   ├── README.md                           # 复用 Foundation Markdown 解析的格式边界
│   │   ├── rules.md                            # 标题、frontmatter、MD025 与代码文档/注释体例
│   │   ├── mappings.yaml                       # 分类到标题/豁免/结构的映射
│   │   ├── validate.py                         # 格式检查；仅调用 Foundation 公开 Markdown 解析契约
│   │   └── tests/                              # CRLF/BOM、围栏、标题机制与失败不改写回归
│   └── entrypoints/                            # [目标/未落地] README、AGENTS 等入口文档体例
│       ├── README.md                           # 人读入口职责与三文件去重规则
│       ├── README.template.md                  # README 体例模板；不代表 INDEX 模板
│       ├── AGENTS.template.md                  # AGENTS 短约束模板
│       ├── entrypoints.schema.json             # 入口文档必需段落与引用字段
│       └── tests/                              # README/AGENTS/INDEX 分工、去重与模板一致性回归
├── profiles/                                   # [目标/未落地] Profile 契约、默认值、合并与兼容
│   ├── README.md                               # 覆盖层次、可配置范围与不可覆盖底线
│   ├── profile.schema.json                     # 默认/领域/Skill/本次要求的统一结构
│   ├── defaults.yaml                           # 默认 Profile；无工程配置层
│   ├── merge.py                                # 按默认→领域→Skill→本次要求合并且保留来源
│   └── tests/                                  # 覆盖顺序、冲突、受众与不可覆盖项回归
├── quality/                                    # [目标/未落地] 质量结果契约与检查组合
│   ├── README.md                               # 机器校验与语义审查的分界、检查组合与失败语义
│   ├── result.schema.json                      # 统一检查结果：通过/违例/不适用/未完成及证据
│   ├── composition.yaml                        # 各检查的就近注册、依赖与可组合顺序
│   ├── semantic-review.md                      # 语义审查记录格式；审查者不能替代授权
│   └── tests/                                  # 结果合同、退出码、缺项与权限边界回归
├── cli/                                        # [目标/未落地] 薄命令适配
│   └── validate.py                             # [目标/未落地] 统一只读校验入口；组合 quality 与就近检查
├── contracts/                                  # 已落地：迁移前的契约真源与兼容入口
│   ├── README.md                               # 布局契约导航
│   ├── audience.md                             # 受众、信息边界与轻流程默认读者表
│   ├── simplify.md                             # A 结构 / B 简明 / C 真源原则
│   ├── documents/
│   │   ├── markdown.md                         # 现行 A/B/C 分类、title/H1 与 MD025 规则
│   │   └── entry-files.md                      # README、AGENTS、INDEX 分工与去重
│   ├── docs-agent/
│   │   ├── execution-spec.md                   # Index 路径、最小探索与错误处理
│   │   └── three-file-spec.md                  # 三文件职责摘要并引用 entry-files
│   └── docs-simplify/
│       └── core-concepts.md                    # simplify 单元的现行概念映射
└── tests/                                      # [目标/未落地] 单包跨能力契约回归与发布冒烟
```

## 文档分类、标题与入口模板归属

现行判定先看 [Markdown 文档规范](contracts/documents/markdown.md)，入口分工再看 [三文件分工](contracts/documents/entry-files.md)。

| 类别 | 典型材料 | `frontmatter title` 与可见 H1 | 模板与职责归属 |
| --- | --- | --- | --- |
| A 人类入口 | `README.md`、`AGENTS.md`、`INDEX-GUIDE.md`、导航型 README | A 类入口默认保留唯一 `# H1`；`title` 仅在生成链或读取约束确需时保留，不双留 | README/AGENTS 的职责与体例归 Writing `formats/entrypoints`；INDEX 正式模板与可嵌入 README 的导航片段归 Indexing Navigation |
| B 机器规约 | per-entity `{ID}.md`、阶段规格、模板、样例、可解析规约 | 默认保留机器消费的 `title`；可见 H1 按所属规约，不得只为消 `MD025` 删除 `title` | 领域模块拥有正式模板与业务约束；Writing 只维护分类和格式映射 |
| C 元数据/混合 | INDEX 增量锚点、兼具人读与规则消费且边界未拆清的说明 | 先拆清边界；暂未拆清时可阶段性双留，并只在同时需要两种标题机制时使用单行 `MD025` 豁免 | 双留是受控例外；一旦只保留一种机制，必须移除豁免 |

**模板和区块归属**：`INDEX-GUIDE.md` 的正式模板、占位结构与导航渲染归 Knowledge Indexing Navigation；可嵌入 `README.md` 的导航片段由 Indexing Navigation 提供，Writing 只声明 README 应在何处引用；已有受管区块的读取、保护、核验与局部更新归 Indexing Blocks。Writing 不创建第二套 INDEX 模板，不执行区块更新，也不以局部区块更新冒充完整导航验收。

## Profile 覆盖顺序与受众边界

`profiles/` 只合并可配置项，顺序固定为 **默认 → 领域 → Skill → 用户本次要求**，没有工程配置层。每一项都保留来源与优先级；高风险或受保护字段不能被低层覆盖。

```yaml
# 示例：只展示可配置项与覆盖来源，不是当前已落地文件
profile:
  defaults:
    source: default
    classification:
      check_order: classify_before_structure
    language:
      concision: standard
    audience:
      scope: generic-maintainer
  domain:
    source: knowledge/authoring
    audience:
      primary_reader: knowledge-maintainer
      evidence_first: true
  skill:
    source: docs-simplify
    language:
      concision: aggressive
    simplification:
      preserve_required_constraints: true
  request:
    source: user-this-request
    language:
      tone: direct
```

- 领域 Profile 与 Skill Profile 可以覆盖默认的可配置表达、受众和检查组合；受众差异归领域或 Skill 的 Writing Profile，检查清单只引用 Profile，不复制受众定义。
- 用户本次要求位于最高可配置层；但**风格配置不得覆盖事实、强制结构、模板章节、验收约束、安全/权限边界或必须保留的契约面**。这些字段不属于可合并风格变量，命中时报告受保护冲突，不静默服从。
- 缺失 Profile 使用默认值；未知字段、非法枚举或跨层冲突给出明确诊断。Profile 版本与 Writing 包版本分别管理，兼容范围由清单声明。

## 机器校验、语义审查与流程权限

| 环节 | 负责内容 | 不负责 |
| --- | --- | --- |
| 机器校验 | `quality/` 定义统一结果契约与检查组合，`cli/validate.py` 提供只读统一入口；调用就近检查验证分类、标题、模板、Profile、链接与结构可判定项 | 不判断未证据化的事实真假，不替代人工语义审查，不执行写入、修复或迁移 |
| 语义审查 | 对读者适配、论证质量、事实与上下文冲突、表达意图和不可机械判定项给出带证据的结论 | 不自行授予写入、重开、推进或完成权限，不把“未审查”记为通过 |
| Collaboration | 决定检查时机、谁审查、如何暂停/恢复、授权范围与复用/失效、重开条件及推进门禁 | 不复制 Writing 的规则、Schema 或检查实现 |

统一入口返回可组合的结果与证据：通过、违例、不适用、未完成分别可辨；必需检查缺失不得聚合为通过，失败与缺项并存时两者都保留。`validate` 全程只读，诊断目标、规则/Profile 版本和证据位置。具体检查随所属能力就近维护，`quality/` 只维护结果契约、Schema、组合与调用边界。推进与授权归 Collaboration，Writing 的检查结果只是流程输入。

## 现有可点击契约与总体设计走查

以下链接均指向本分支当前存在的文件；目标目录不以可点击链接出现。

| 当前入口 | 现行职责 | 目标位置 |
| --- | --- | --- |
| [契约总览](contracts/README.md) | 布局类契约导航 | 后续按能力迁入 `common/`、`formats/` 与 `quality/`，不复制真源 |
| [受众与语言](contracts/audience.md) | 受众检查维、违例分流、举证与默认读者表 | `common/audience/`；受众差额留领域/Skill Profile |
| [精简写作原则](contracts/simplify.md) | 结构、简明、真源与模板硬结构保护 | `common/simplification/` |
| [Markdown 文档规范](contracts/documents/markdown.md) | A/B/C 分类、title/H1、MD025 规则 | `formats/classification/` 与 `formats/markdown/` |
| [三文件分工](contracts/documents/entry-files.md) | README、AGENTS、INDEX 职责与去重 | `formats/entrypoints/`；INDEX 模板仍归 Indexing Navigation |
| [docs-agent 执行契约](contracts/docs-agent/execution-spec.md) | Index 路径、探索范围与错误处理 | `formats/entrypoints/` 的现行引用 |
| [三文件职责摘要](contracts/docs-agent/three-file-spec.md) | 指向现行入口分工，不复制正文 | `formats/entrypoints/` 的兼容入口 |
| [docs-simplify 概念](contracts/docs-simplify/core-concepts.md) | 单元形态与精简原则映射 | `common/simplification/` 的现行引用 |

从 [Agent 模块化架构设计](../../../DESIGN.md) 可定位 Writing 位于 Core（1 包）、依赖方向为 Core Writing → Core Foundation，并可核对导航目录不计数。协作门禁与推进边界见 [文档产出闸门](../collaboration/contracts/gates.md) 和 [单元/段落推进协议](../collaboration/contracts/unit-cycle.md)；技能路由见 [共享工作流路由](../../../skills/routing.md)。

## 独立升级验收条件

Writing 作为一个发布单元升级时，必须同时证明：

1. **身份、版本与清单**：`manifest.yaml` 唯一可解析，`kind + name` 与版本可核验；清单格式、公开契约、Profile Schema、模板映射和检查结果 Schema 的版本分别声明兼容范围。
2. **直接依赖与边界**：只声明实际使用的 Foundation 公开能力与公开资源；不依赖 Skill、`agent/dev/`、领域私有文件或 Indexing 内部实现；无运行依赖环。
3. **公开资源按需可达**：`common/`、`formats/`、`profiles/`、`quality/` 与 `cli/validate.py` 的公开资源在源码树和隔离安装树均可定位；不需要加载整个包即可读取单个资源，未公开文件不算入口。
4. **规则与 Schema 一致**：每条可枚举规则只在其所属能力维护；`rules.yaml`/`mappings.yaml`、Schema、默认 Profile、检查器与正式模板引用一致，不存在重复正文或未注册检查。
5. **Profile 兼容**：默认、领域、Skill、本次要求的覆盖顺序可重复；缺失、未知、冲突字段有诊断；风格覆盖不能突破事实、强制结构、验收或权限边界。
6. **机器校验与模板一致**：模板要求的标题、章节、占位与去重规则能被对应检查识别；校验器直接解析正式模板或使用其公开版本化映射，不靠手工同步；结果契约能区分通过、违例、不适用与未完成。
7. **验证组合与权限边界**：统一入口只读且组合所有必需检查；缺项/不可读依赖返回未完成，不能冒充通过；语义审查结论保留证据，推进与授权仍由 Collaboration 决定。
8. **回归与恢复**：包内回归、直接消费者 Profile 兼容和模板/校验一致性夹具通过；校验失败不修改文件，失败更新不破坏旧版本、配置或共享资源，并可从版本化诊断与检查点恢复。

## 公开输入输出

- 输入：文档/文本、文档分类 A/B/C 判定上下文、受众与 Profile 分层（默认→领域→Skill→本次要求）、质量检查项与模板。
- 输出：文档体例/标题约定（title、H1、MD025 判定）、精简与一致性检查结果、机器校验/语义审查报告、模板与 Profile 合并结果；违反事实/强制结构/验收约束的配置被拒绝。
- 影响：本包为 1 个共用发布单元（`manifest.yaml` 一个版本），按需加载公开资源；模板正式归属见 Indexing Navigation。
