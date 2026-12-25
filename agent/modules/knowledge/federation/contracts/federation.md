# 业务 knowledge 引用规范

> **定位**：四层业务 `knowledge/**` 可引用的目标、跨层形态及写入边界唯一真源。不适用于 `agent/modules/**` 中除本文件白名单外的任意路径；Agent 元知识可链规则与布局文档。联邦清单、HTTP 生成与校验算法见下文「联邦清单与消费定位」。

## 允许目标与形式

层级从高到低：`enterprise`、`business`、`system`、`application`。跨层只许向上链接。跨层回写禁则见 [关系模型](../../ontology/model/contracts/relations.md#动词与双向要求)：上层不登记下层首次定义实体（关系段与正文均不点名），由下层单侧指向上层。

| 目标 / 情况 | 允许形式 | 禁止 |
| --- | --- | --- |
| 同层 `knowledge/**` | bundle-relative 链接 | 链同层 knowledge 外的 ADR、阶段产物、层根 INDEX/index 等文档 |
| 五视角 meta（合一） | Markdown 链解析到 `agent/modules/knowledge/instance/contracts/perspective-meta.md`，节锚点 `#业务视角` 等；元库从当前文件深度相对到根，安装后重写到 DOC_DIR 下 `.agents/modules/` | 其他 `agent/**`；非白名单目标手写爬层路径 |
| 上层首次定义实体，已登记 `type: parent` | 按 [联邦配置契约](federation.md)生成首次定义层 SSOT 的 HTTP | 手写跨 DOC_DIR 相对路径、逻辑 `/enterprise/knowledge/...` 前缀、与生成结果不同的 URL；不链中间层 |
| 无 `type: parent` 的上层实体 | 纯 ID | 跨层 HTTP 或文件路径 |
| 更低层实体 | **不**在上层关系段/正文登记（回写类边禁止）；例外仅 `PD.uses_to`→SYS 纯 ID | Markdown 链、HTTP、联邦槽位路径、正文点名下层实体 ID；`children`/`implemented_by`/`mapped_by` 等回写 |
| PD 消费跨方案 SYS | `uses_to` 写纯 SYS ID；目标 SSOT 由 [消费定位登记](federation.md) 解析 | 用 child 改变 SYS 归属；正文手写下层 HTTP；以消费登记代替业务关系；把 SYS 写入 `implemented_by`/`mapped_by` |
| `resource` 等字段的库外资产名 | 外部 URI、表名、API 名、仓名（纯文本） | Markdown 链或路径字面量指向 `{DOC_DIR}/knowledge/` 外的文档文件；ADR 只摘录要点，无要点写尚无 |

`SYS` 的上游边、`PM→PD`、`DS→DD`、`MW→TC` 等跨层实现/对标边固定由下层纯 ID 指向上层，上层不回写，按 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)处理。

表中纯 ID 均指 [命名规范](../../instance/contracts/identity.md#身份范围与限定引用) 定义的完整身份；限定符中的 `/` 不是本地文件路径。完整身份与实际文件链接必须一致，不能凭显示文字掩盖错链。既有裸 MS/API ID 的消歧和工具兼容按命名规范处理。

实体正文不写「来源身份」或 `## 依据与证据`（[来源核对](../../instance/contracts/okf.md#来源核对)）。来源核对在 distill/archive 等过程材料完成，见 [来源核对](../../instance/contracts/okf.md#来源核对)。业务 `knowledge/**` 内的 Markdown 链仍须遵守上表边界。

## 上游实体与目录宿主

首次定义在上层的实体，下层不建同 ID 的 reference 实体文件，不重复字段语义；目录宿主可留。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)，实体落点与路径父级见 [知识布局](../../instance/contracts/storage.md)。

## 读取与写入分离

技能可读取 businesss、阶段产物、联邦槽位等 knowledge 外源；写入 `knowledge/**` 的正文、链接、路径字面量及 frontmatter 外指须满足上表。读取外源不意味着可把源文档链接写入知识正文。`{DOC_DIR}/INDEX-GUIDE.md` 另受下一节约束。

## 层根索引引用

四层业务库的 `{DOC_DIR}/INDEX-GUIDE.md` 只引用该文档根内的 `knowledge/**`。不适用于元库根指南，也不适用于非白名单的 `agent/modules/**`（业务正文链 perspective-meta 见上表白名单）。

允许指向同一 `{DOC_DIR}/knowledge/**` 的 bundle-relative Markdown 链接。`docs-build:entity-index` 块内已有的 knowledge 链接保持原样。

禁止：

- Markdown 链接或路径字面量指向 knowledge 以外的文档，包括层根 README、DESIGN、index、TODO-LIST、knowledge-links、adr、阶段目录、ideas、联邦槽位、Agent 树、仓根配置和元库根指南
- 把只写在这些文档里的事实抄进指南

可以读取 knowledge 外文档。读取不产生链接、路径或转写。没有 knowledge 落点的小节写 `[未索引]`，原因写「不在 knowledge，本指南不引用」，不列出被排除文档的路径。

## 校验与违规修复

跨层 HTTP 使用统一生成函数，默认离线比对；清单解析与本机目标检查见 [联邦配置契约](federation.md)。

在已有修订授权内，可机械修复的库外/下层文档去链或改完整身份；跨层手写路径改为生成 HTTP，无 parent 则完整身份。身份、目标层或实体不明时停止受影响写入，列清单交用户确认。不得把 `/knowledge/...` 回退到下游 bundle。

无 parent 的跨层 HTTP 是确定性违规；已登记但目标暂不可读是待核实，不能据此判目标不存在。外库不可读时报告本地与跨库结果，完成边界见 [统一校验](../../../platform/validation/contracts/quality.md)；不能仅凭 URL 格式正确宣称内容已核实。

## 联邦清单与消费定位

> **职责**：`knowledge-links.yaml` 的归属与消费定位、工作区路径、跨层引用及联邦写入保障。
> **边界**：层级与实体归属见 [modules/knowledge/ontology/model/contracts/governance.md](../../ontology/model/contracts/governance.md)；允许引用什么见 [modules/knowledge/federation/contracts/federation.md](federation.md)；槽位落点见 [modules/knowledge/instance/contracts/storage.md](../../instance/contracts/storage.md)。本文不定义建联操作步骤。

## 清单结构

每个文档根使用 `knowledge-links.yaml`；`type` 必写，规范允许 `parent`、`child`、`meta`、`dependency`。统一 Python 读取器与 kb-link 已支持 `dependency` 读写，见[实现边界](#实现边界)。

| type | 字段 | 约束 |
| --- | --- | --- |
| `parent` | `repository`、`path`、`dir`、`name`、`label` | 下级登记唯一归属上级；`dir` 为上级 DOC_DIR；已建联时恰好一条，未建联时可无；公司无 parent |
| `child` | 同上 | 上级登记下级；`dir` 为下级 DOC_DIR |
| `meta` | `repository`、`path`、`dir` | `dir` 为本库 KNOWLEDGE_TYPE，指向元仓模板子树；不带 name/label |
| `dependency` | `repository`、`path`、`dir`、`name`、`label`、`target_layer`、`entity_ids` | 消费方单边登记外库 SSOT 定位；不建立归属或槽位 |

`label` 缺省等于 `name`。parent/child 层别由所在库的 KNOWLEDGE_TYPE 与条目 `type` 决定，键上不写层前缀。parent 只允许治理规定的相邻上层，一库最多一个 parent。

`kb-install` 重装保留已有清单；meta 的 repository 允许本地 Git 克隆来源，parent/child/dependency 仍要求远端 URL。现行清单为 `knowledge-links.yaml`；`knowledge-parent.yaml` 非现行契约，工具不读写。登记、换父与注销步骤见 [kb-link](../../../../skills/kb-link/SKILL.md)。

### 消费定位

`dependency` 只解决纯 ID 定位，不重复业务关系。PD 维护共享 SYS 的消费关系；SYS 的消费方汇总由 PD 派生，规则见[治理](../../ontology/model/contracts/governance.md)及[关系模型](../../ontology/model/contracts/relations.md)。不得用 child 登记消费方，或为了消费 SYS 而换其 parent。

- `target_layer` 必须是四层之一，并与目标库配置、目标实体首次定义层相符；`dir` 是目标库实际 DOC_DIR。
- `entity_ids` 是非空、无重复的 YAML 单行字符串列表，保存目标的规范身份；APP/MS/API 使用[命名规范](../../instance/contracts/identity.md)的限定身份。其余字段仍为单行字符串。
- 先按关系目标身份精确命中 `entity_ids`，再由 `path` + `dir` 定位目标库，读取目标实体核对身份与唯一正文。不得按文件名相似度、首个命中或目录名猜选；同一身份映射多个 SSOT 即冲突。
- 归属链已经唯一定位的实体不重复登记；跨归属树消费使用 dependency。登记不赋予写权限、不产生反向登记、不挂槽位、不进入上行蒸馏树。
- 外库不可读时可报告“本地通过、跨库待核实”，不得把纯 ID 当作已验证。相关删除、迁移或注销在跨库影响核实前不能闭环，按[统一校验](../../../platform/validation/contracts/quality.md)处理。

## 标量与写入保障

下述单行标量与旧读写器规则适用于 parent/child/meta；dependency 的 entity_ids 行内列表由 Python 读写器处理；升级后的 kb-link 与 kb-install 使用该路径。

清单字段使用单行字符串：双引号支持 `\\`、`\"` 转义，单引号以 `''` 表示一个单引号；裸值按字面读取。未闭合引号、未知双引号转义及控制字符报错；不支持多行、锚点、对象或字段行内注释语法。写入器统一输出双引号，保留中文、空格、反斜杠与引号。

严格读取校验全部条目；维护读取按选中条目汇总字段错误，`type` 歧义全局拒绝。两者共享标量编解码，各自保留结构与错误处理规则，不作为通用 YAML 解析器。

写入前校验全部字段、数组与路径，dry-run 同样校验。目标仅允许普通文件或不存在，末段软链（含失效链接）、目录及其他特殊文件均拒绝；合法父目录软链可用。先写同目录临时文件，再原子替换；校验或 IO 失败不截断原文件，已有权限位保留，新文件为 `0644`。

现有原子替换只覆盖单份清单；owner/ACL/扩展属性与掉电持久化不在保留契约内。升级入口同时提供下节的本机冲突检测与双边恢复，不承诺跨库同时提交。

仓库身份比较只忽略单个末尾 `/`；`.git`、大小写与 SSH/HTTPS 差异不自动等价。下节 HTTP 展示转换不用于身份判重。

### 并发与部分失败

kb-link 写入及 kb-install 的 meta 登记共用以下保障；安装模板复制本身仍按安装器的部分失败规则处理：

1. 按参与文档根的规范绝对路径排序取得本机排他锁，核对文件读取指纹后再写；写入和恢复均须保留他人的后续编辑。锁冲突、指纹变化或无法确认锁持有者时停止，不能覆盖或擅自清锁。
2. 不写操作记录。写入直接落目标文件。涉及另一库的更改仍须相应授权。
3. 没有操作记录可续办。失败时保留已经落下的目标文件。冲突或范围变化先修订计划，不盲目重跑、回滚或覆盖。
4. 跨库待核实不能把删除、迁移或注销称为整体完成。未闭环不留下操作记录或待办指针。
5. 本机锁不协调不同机器。各仓按 Git 工作流集成后重新核对双边登记、消费定位、有效依赖与引用；Git 合并成功不等于语义通过。

不保留操作 YAML。本机锁只在单次写入期间排他，进程退出即释放，不留下待办指针。dry-run 不创建操作记录。

换父的旧父清理仍须另行授权：旧父单元只修改自身登记及槽位，目标新 parent 与正文只读核对。关联清理完成后须修订计划再预览写入，不能按操作 ID 续办。失联注销可完成源侧步骤，但保留目标侧待核实，不能以局部成功关闭整体操作。

## knowledge-links 路径契约

所有条目的 `path` 只保存字面量 `${WORK_SPACE}/仓库相对路径`；工作区根可写 `${WORK_SPACE}`。

1. 从清单所属库的 `.docsconfig` 读取 `AGENT_ROOT`、`AGENT_DIR`。
2. 从该 Agent 树的 `configs` 读取 `WORK_SPACE`。不得用同名环境变量覆盖，不执行 `eval` 或任意变量展开。
3. 解析后校验工作区边界，包括 `..` 与符号链接。配置缺失、未展开的 `~/…` / 绝对路径、越界均报错停止。
4. 写入接口先校验本机路径，再转成占位符；双边建联分别使用各库配置。Bash 边界检查依赖 Python 3。

迁移旧清单时，仅把工作区前缀换成 `${WORK_SPACE}`，保留其余字段；越界项不迁移。读取器与已授权清单一起迁移；未迁移清单不再兼容。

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
| repository / ref / dir 变化 | kb-link 扫描下级 `*/knowledge/**`，替换旧 web_base；换上级时须传 `--rewrite-http` 才替换旧 HTTP 前缀 |
| unlink | 先核实并解除或迁移有效依赖；在已授权范围内移除登记/槽位并将失去 parent 的 HTTP 降级纯 ID。不能合法降级或跨库影响未核实时保留未闭环状态 |

注销结果分别报告“登记/槽位已处理”“引用已降级”“跨库校验状态”；全部适用项通过才称注销完成。历史证据关联不阻止删除，仍生效的事实依赖须先处理，见[证据规范](../../instance/contracts/okf.md#来源核对)。

## 实现边界

kb-link 的 `--dependency-add/--dependency-remove` 按完整 ID 增量维护单边登记，`--clear` 明确清空该目标条目；不改变业务关系或建立槽位。既有 link、换父、unlink 与实际 repair 写入共用 Python 计划器。kb-install 在模板写入前持同一锁，保留 dependency；meta 登记走同一计划器；未升级的六数组 Bash 写入 API 仍拒绝 dependency，不能直接用于新清单。

新身份、消费登记与治理元数据的采用须按 [Profile v2](../../instance/contracts/profile.md) 记录基线及兼容结果。HTTP 生成器按已核实完整身份定位已读的实际 SSOT 文件；身份歧义或归属未核实时不生成可能错指的 URL。

`--unlink --downgrade-http` 在已授权计划中将核实到唯一 SSOT 的 HTTP 改为完整身份；身份未知、有效消费或证据依赖未解除时阻塞。`--rewrite-http` 仅适用于 link，保留前缀改写语义，写后仍须通过引用校验；不证明新目标真实存在。来源版本证据另按[证据规范](../../instance/contracts/okf.md#来源核对)保存，不以固定 `main` 链接冒充内容基线。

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
