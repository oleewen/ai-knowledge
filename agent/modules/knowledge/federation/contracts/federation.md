# 业务 knowledge 引用规范

> **定位**：四层业务 `knowledge/**` 可引用的目标、跨层形态及写入边界唯一真源。不适用于 `agent/modules/**` 中除本文件白名单外的任意路径；Agent 元知识可链规则与布局文档。关系元数据、路径定位、HTTP 生成与校验算法见下文。

## 允许目标与形式

层级从高到低：`enterprise`、`business`、`system`、`application`。跨层只许向上链接。跨层回写禁则见 [关系模型](../../ontology/model/contracts/relations.md#动词与双向要求)：上层不登记下层首次定义实体（关系段与正文均不点名），由下层单侧指向上层。

| 目标 / 情况 | 允许形式 | 禁止 |
| --- | --- | --- |
| 同层 `knowledge/**` | bundle-relative 链接 | 链同层 knowledge 外的 ADR、阶段产物、层根 INDEX/index 等文档 |
| 五视角 meta（合一） | Markdown 链解析到 `agent/modules/knowledge/instance/contracts/perspective-meta.md`，节锚点 `#业务视角` 等；元库从当前文件深度相对到根，安装后重写到 DOC_DIR 下 `.agents/modules/` | 其他 `agent/**`；非白名单目标手写爬层路径 |
| 上层首次定义实体，已登记有效 parent 关系 | 按本文生成首次定义层 SSOT 的 HTTP | 手写跨 DOC_DIR 相对路径、逻辑 `/enterprise/knowledge/...` 前缀、与生成结果不同的 URL；不链中间层 |
| 无有效 parent 关系的上层实体 | 纯 ID | 跨层 HTTP 或文件路径 |
| 更低层实体 | **不**在上层关系段/正文登记（回写类边禁止） | Markdown 链、HTTP、`references` 路径、正文点名下层实体 ID；`children`/`implemented_by`/`mapped_by` 等回写 |
| SC 使用其他系统的 SC | `uses_to` 写纯 SC ID；目标 SSOT 由 [消费定位](#消费定位) 解析 | 用 child 改变 SC 归属；正文手写下层 HTTP；以消费引用代替业务关系；把消费方写入 `implemented_by`/`mapped_by` |
| `resource` 等字段的库外资产名 | 外部 URI、表名、API 名、仓名（纯文本） | Markdown 链或路径字面量指向 `{DOC_DIR}/knowledge/` 外的文档文件；ADR 只摘录要点，无要点写尚无 |

`SYS` 的上游边、`PM→PD`、`DS→DD`、`MW→TC` 等跨层实现/对标边固定由下层纯 ID 指向上层，上层不回写，按 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)处理。

表中纯 ID 均指 [命名规范](../../instance/contracts/identity.md#身份范围与限定引用) 定义的完整身份；限定符中的 `/` 不是本地文件路径。完整身份与实际文件链接必须一致，不能凭显示文字掩盖错链。既有裸 MS/API ID 的消歧和工具兼容按命名规范处理。

实体正文不写「来源身份」或 `## 依据与证据`（[来源核对](../../instance/contracts/okf.md#来源核对)）。来源核对在 distill/archive 等过程材料完成，见 [来源核对](../../instance/contracts/okf.md#来源核对)。业务 `knowledge/**` 内的 Markdown 链仍须遵守上表边界。

## 上游实体与目录宿主

首次定义在上层的实体，下层不建同 ID 的 reference 实体文件，不重复字段语义；目录宿主可留。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)，实体落点与路径父级见 [知识布局](../../instance/contracts/storage.md)。

## 读取与写入分离

技能可读取业务库、阶段产物、历史槽位等 knowledge 外源；写入 `knowledge/**` 的正文、链接、路径字面量及 frontmatter 外指须满足上表。读取外源不意味着可把源文档链接写入知识正文。`{DOC_DIR}/INDEX-GUIDE.md` 另受下一节约束。

## 层根索引引用

四层业务库的 `{DOC_DIR}/INDEX-GUIDE.md` 只引用该文档根内的 `knowledge/**`。不适用于元库根指南，也不适用于非白名单的 `agent/modules/**`（业务正文链 perspective-meta 见上表白名单）。

允许指向同一 `{DOC_DIR}/knowledge/**` 的 bundle-relative Markdown 链接。`docs-build:entity-index` 块内已有的 knowledge 链接保持原样。

禁止：

- Markdown 链接或路径字面量指向 knowledge 以外的文档，包括层根 README、DESIGN、index、TODO-LIST、历史 `knowledge-links.yaml`、adr、阶段目录、ideas、历史槽位、Agent 树、仓根配置和元库根指南
- 把只写在这些文档里的事实抄进指南

可以读取 knowledge 外文档。读取不产生链接、路径或转写。没有 knowledge 落点的小节写 `[未索引]`，原因写「不在 knowledge，本指南不引用」，不列出被排除文档的路径。

## 校验与违规修复

跨层 HTTP 使用统一生成函数，默认离线比对；清单解析与本机目标检查见 [联邦配置契约](federation.md)。

在已有修订授权内，可机械修复的库外/下层文档去链或改完整身份；跨层手写路径改为生成 HTTP，无 parent 则完整身份。身份、目标层或实体不明时停止受影响写入，列清单交用户确认。不得把 `/knowledge/...` 回退到下游 bundle。

无 parent 的跨层 HTTP 是确定性违规；已登记但目标暂不可读是待核实，不能据此判目标不存在。外库不可读时报告本地与跨库结果，完成边界见 [统一校验](../../../platform/validation/contracts/quality.md)；不能仅凭 URL 格式正确宣称内容已核实。

## 关系元数据与消费定位

> **职责**：每库根 `knowledge.yaml` 的库身份、层级、归属、消费引用与库定位；历史 `.docsconfig`/`knowledge-links.yaml` 只作只读兼容与迁移输入。
> **边界**：层级与实体归属见 [治理规则](../../ontology/model/contracts/governance.md)；可引用的目标见上表；操作步骤见 [kb-link](../../../../skills/kb-link/SKILL.md) 与 [kb-migrate](../../../../skills/kb-migrate/SKILL.md)。

### 关系结构

每个知识库目录根使用 `knowledge.yaml`。必填字段：`schemaVersion: "1.0.0"`、`id`（`KB-<UUID>`，稳定身份）、`name`（可读名称）、`layer`（`enterprise|business|system|application`）。关系字段可省略：

| 字段 | 形态 | 约束 |
| --- | --- | --- |
| `parent` | 单条引用对象 | 至多一条；目标须为相邻上层（`application→system→business→enterprise`）；禁止自关联与归属环 |
| `children` | 引用对象列表 | 可多项；同级或下级声明须与目标实际元数据一致 |
| `references` | 引用对象列表 | 只由消费库单侧声明；不改变归属、不要求对方回写、不进入上行蒸馏树 |

每条引用只允许 `id`、`repository`、`directory` 三个键，不得附加凭据、展示快照或缓存路径：

- `id` 为目标库稳定身份；解析后必须与目标 `knowledge.yaml` 的 `id` 一致。
- `repository` 为 `local`（同一仓库）或不含凭据的远端仓库地址。
- `directory` 为库目录相对仓库根的 POSIX 路径，仓库根写 `.`；不得绝对路径、`..`、URL 保留字符、链接或嵌套 Git 仓库。

`parent` 与 `children` 双边声明存在、互指同一库且 `id`/`repository`/`directory` 一致时关系才生效。只有单边声明、层级不相邻、目标不可核实或声明冲突时报告未生效原因，不按单边猜测生效。`references` 仅声明消费定位：按 `repository` + `directory` 找到目标库、复验身份，不授予写权限，不替代业务关系，也不把消费方加入归属树。

## 库定位与路径

库定位不信任缓存或展示路径，每次由引用与实际文件核验：

1. `local` 只能定位同仓库相对目录，当前仓库须位于配置的工作区 `WORK_SPACE` 内；直接核对目标库身份。
2. 远端地址按 `WORK_SPACE` 内实际 Git 仓库副本的远端规范化匹配，并复验目标目录的 `knowledge.yaml`。找到多份副本时报告歧义；未找到时提示确认克隆，不静默克隆或扫全盘猜选。
3. `WORK_SPACE` 从 `~/.agents/configs` 或显式参数读取，须为安全的绝对目录；不得用同名环境变量覆盖，不执行 `eval` 或任意变量展开。
4. 日常读取使用本地工作副本；正式提炼默认读取远端默认分支已提交快照并记录实际 commit。显式指定分支、提交、本地或路径时保留对应来源证据；缺失不静默降级，不切换用户分支，不覆盖工作区。

历史 `.docsconfig` 和 `knowledge-links.yaml` 中的路径写法仅由历史读取与迁移入口解析，不作为新库格式；新写入只使用上述三字段引用。

## 消费定位

`references` 只解决外库定位，不重复业务关系。消费方 SC 单侧声明 `uses_to`，提供方不因此回写消费清单；规则见[治理](../../ontology/model/contracts/governance.md)及[关系模型](../../ontology/model/contracts/relations.md)。不得用 `children` 登记消费方或为了让一个库消费 SC 而更换其 parent。

- 先按引用中的 `id` 与 `directory` 复验目标库身份，再按业务实体自身完整身份在目标库定位唯一 SSOT；不得按文件名相似度或目录名猜选。
- 归属链已经唯一定位的实体无需在 `references` 重复登记；跨归属树消费使用 `references`。
- 外库不可读时可报告“本地通过、跨库待核实”，不得把纯 ID 当作已验证。相关删除、迁移或注销在跨库影响核实前不能闭环，按[统一校验](../../../platform/validation/contracts/quality.md)处理。

## 关系写入保障

`kb-link` 的 `view` 只读报告声明、生效状态与问题；`preview` / `reference-preview` 生成包含各侧 `before`/`after`、写入文件与授权摘要的不可变计划；`apply` / `reference-apply` 仅在授权摘要与当前范围、基线一致时写入。

- 写入前校验全部字段、路径、层级与目标身份；`side` 显式选择单边授权范围，默认双边归属写入需两侧一致；未获另一方许可不得静默降级或改写对方文件。
- 目标元数据必须是普通文件；写入使用临时文件与原子替换，保留已有权限位，不截断原文件。
- 每个参与库在提交前复核读取基线；他方后续编辑导致基线变化时停止覆盖。
- 多库按顺序逐个提交，不承诺跨库原子性或跨机器锁。部分失败时保留已写一侧，返回已写与未写的明确结果；不写操作日志，不自动回滚。冲突或范围变化后先重新 `view`/预览，仅对未生效部分重新预览授权并处理。

## 历史结构只读与迁移

历史库的 `.docsconfig`（含 `LIBRARY_ID`、`KNOWLEDGE_TYPE`、来源基线与模型字段等）和 `knowledge-links.yaml`（`parent`/`child`/`meta`/`dependency`）继续由只读校验、索引、提炼与迁移入口兼容读取；旧槽位软链不再创建、补齐或修复，已有文件保持原样。新流程不提供独立安装、重置、升级或发布命令，也不向 `knowledge.yaml` 写入 Agent 版本、发布基线、绝对路径、缓存或同步状态。

迁移由 [kb-migrate](../../../../skills/kb-migrate/SKILL.md) 专用执行：识别已知旧结构，无损转换为 `knowledge.yaml`，保留正文、稳定身份及 `.docsconfig` 中非 KB 配置；未知格式/版本、身份冲突或外改立即停止。预览给出映射、保留与验证结果，执行需批准摘要并在仓库 Git 元数据目录保留备份与批次记录；失败或中断只回退本批未被后续修改的文件，外改文件保留并报告。历史发布基线仅作为迁移来源信息，不成为新库运行时依赖。

## HTTP 生成

技能、kb-link 与校验共用同一生成规则，禁止手写不同的 href：

1. 输入[完整身份](../../instance/contracts/identity.md#身份范围与限定引用)与[首次定义层](../../ontology/model/contracts/governance.md#各层聚焦摘要)，沿 parent 链到该层；裸 MS/API ID 仅在归属链及查找范围内已证明唯一时兼容补全。
2. 解析根优先 `{repository}/{dir}`，否则用 `{path}/{dir}` 本机定位。
3. `repository` 的 SSH 地址转 HTTPS、去 `.git`；HTTP `ref` 固定 `main`。
4. GitHub / Gitee 使用 `/blob/{ref}/`；GitLab 使用 `/-/blob/{ref}/`。
5. 先核对完整身份、归属链与实体台账，定位唯一 SSOT 文件，再编码该文件的仓内路径；不链中间层。新建落点按**目标层**布局推导，见 [modules/knowledge/instance/contracts/storage.md](../../instance/contracts/storage.md#文件与目录落点)。既有 `entity_relpath` 仅可处理已支持且唯一的旧形态，不把限定身份的 `/` 当作实体路径传入。

未知宿主不生成 HTTP，只以 `path` + `dir` 定位；本机不存在时正文保持 ID。无 parent 的降级、向下反向边及可链接范围以[引用规范](federation.md)为准。

## 变更与离线校验

| 场景 | 要求 |
| --- | --- |
| 有 parent | href 必须等于推导的 web_base + 目标层 relpath；本机 path 存在时再查文件 |
| 无 parent | 跨层 HTTP 判失败；不得把 `/knowledge/...` 回退到下游 bundle |
| 校验方式 | 默认离线，不发 HTTP GET |
| repository / ref / dir 变化 | 通过 kb-link 的关系预览与授权更新变更声明；不扫描或改写下级 `*/knowledge/**` 正文及旧 web_base，失效引用由只读检查报告并交由内容维护流程处理 |
| unlink | 先核实并解除或迁移有效依赖；在已授权范围内更新关系声明，失去 parent 的引用由只读检查报告为失效，不自动改写正文或槽位；不能合法解除或跨库影响未核实时保留未闭环状态 |

注销结果分别报告“登记/槽位已处理”“引用已降级”“跨库校验状态”；全部适用项通过才称注销完成。历史证据关联不阻止删除，仍生效的事实依赖须先处理，见[证据规范](../../instance/contracts/okf.md#来源核对)。

## 实现边界

- 关系读写由 `modules.knowledge.federation.relationships` 提供，CLI 入口为 [kb-link/scripts/link.py](../../../../skills/kb-link/scripts/link.py)：`view`、`preview`、`apply`、`reference-preview`、`reference-apply`。不提供旧 `--dependency-*`、`--check/--repair`、`--rewrite-http` 或槽位维护参数。
- 历史结构转换由 `modules.knowledge.federation.migration` 提供，CLI 入口为 [kb-migrate/scripts/migrate.py](../../../../skills/kb-migrate/scripts/migrate.py)：`preview`、`apply`、`rollback`。旧格式解析只开放给迁移入口和历史只读兼容层。
- `links.py`、`slots.py`、`manifest/`、`operations/` 等旧读取/操作模块仅为历史只读兼容与既有校验保留；不得作为新写入路径。`kb-init` 不读取、创建或修复槽位和旧清单。
- 新身份、消费引用与治理元数据的采用须按 [Profile v2](../../instance/contracts/profile.md) 记录基线及兼容结果。HTTP 生成器按已核实完整身份定位已读的实际 SSOT 文件；身份歧义或归属未核实时不生成可能错指的 URL。来源版本证据另按[证据规范](../../instance/contracts/okf.md#来源核对)保存，不以固定 `main` 链接冒充内容基线。

## BI 逐层继承与查值

调用 `modules.knowledge.federation.identity_contract.query_identity(docs_dir, "BI-ORDER")` 沿唯一相邻 parent 查企业主定义。返回按标识索引的维度和参与合并的文件路径。只读 v2。每个下层库可在一个已有宿主上为该 BI 声明增量，单独引用不改变继承。

以下三组字段分别置于对应实体的 `ontology` 映射，数组编码为 JSON 字符串。

```yaml
# 企业 BI-ORDER
dimensions: '[{"id":"region","semantics":"配送区域","required":true,"value_sources":["explicit"]},{"id":"customer","semantics":"客户类型","required":false,"value_sources":["handoff_context"]}]'
---
# 业务 BO-ORDER
identity_contract: BI-ORDER
dimensions: '[{"id":"customer","required":true,"value_sources":["handoff_context"]}]'
---
# 系统 SYS-FF
identity_contract: BI-ORDER
dimensions: '[{"id":"warehouse","semantics":"仓库类型","required":true,"value_sources":["business_object_lookup"]}]'
```

应用继承三个必选维度。新增或升级必选需声明[取值来源](../../ontology/model/schemas/schema.json)，不得删除、降级、换义或扩大来源。可用 `combination_constraints` 追加约束，`if/forbids` 表示两维互斥，`when/requires` 表示前者出现时后者必需。

查询可传 `values={"region":"CN","customer":"B2B","warehouse":"bonded"}` 和 `sources={"region":"explicit","customer":"handoff_context","warehouse":"business_object_lookup"}`。缺必选值或来源返回 `UNVERIFIED`，非法来源或组合返回 `FAIL`。通过后用 `value_key` 比较同一 BI 下的字符串赋值，无需登记实例或枚举组合。
