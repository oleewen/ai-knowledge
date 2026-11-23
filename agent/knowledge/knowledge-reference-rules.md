# 业务 knowledge 引用规范

> **定位**：四层业务 `knowledge/**` 可引用的目标、跨层形态及写入边界唯一真源。不适用于 `agent/knowledge/**`；Agent 元知识可链规则与布局文档。联邦清单、HTTP 生成与校验算法见 [federation-config.md](federation-config.md)。

## 允许目标与形式

层级从高到低：`company`、`solution`、`system`、`application`。跨层只许向上链接。跨层回写禁则见 [关系模型](entity-relations.md#动词与双向要求)：上层不登记下层首次定义实体（关系段与正文均不点名），由下层单侧指向上层。

| 目标 / 情况 | 允许形式 | 禁止 |
| --- | --- | --- |
| 同层 `knowledge/**` | bundle-relative 链接 | 链同层 knowledge 外的 ADR、阶段产物、层根 INDEX/index 等文档 |
| 五份视角 meta | Markdown 链解析到 `agent/knowledge/{business,product,application,data,technical}-meta.md`，可带锚点；元库从当前文件深度相对到根，安装后重写到 DOC_DIR 下 `.agents/knowledge/` | 其他 `agent/**`；非白名单目标手写爬层路径 |
| 上层首次定义实体，已登记 `type: parent` | 按 [联邦配置契约](federation-config.md)生成首次定义层 SSOT 的 HTTP | 手写跨 DOC_DIR 相对路径、逻辑 `/company/knowledge/...` 前缀、与生成结果不同的 URL；不链中间层 |
| 无 `type: parent` 的上层实体 | 纯 ID | 跨层 HTTP 或文件路径 |
| 更低层实体 | **不**在上层关系段/正文登记（回写类边禁止）；例外仅 `PD.uses_to`→SYS 纯 ID | Markdown 链、HTTP、联邦槽位路径、正文点名下层实体 ID；`children`/`implemented_by`/`mapped_by` 等回写 |
| PD 消费跨方案 SYS | `uses_to` 写纯 SYS ID；目标 SSOT 由 [消费定位登记](federation-config.md) 解析 | 用 child 改变 SYS 归属；正文手写下层 HTTP；以消费登记代替业务关系；把 SYS 写入 `implemented_by`/`mapped_by` |
| `resource` 等非「依据与证据」字段的库外资产名 | 外部 URI、表名、API 名、仓名（纯文本） | Markdown 链或路径字面量指向 `{DOC_DIR}/knowledge/` 外的文档文件；ADR 只摘录要点，无要点写尚无 |
| `## 依据与证据` 段 | 同层/跨库的 `{DOC_DIR}/knowledge/**`：bundle-relative 链，或来源身份（见 [知识证据](knowledge-evidence.md)） | 链或路径指向 knowledge 外（含 ADR、INDEX、阶段产物、槽位、仓根）；来源身份仓内路径越出对方 `{DOC_DIR}/knowledge/` |

`SYS` 的两条上游边、`PM→PD`、`DS→MDG`、`MW→TS` 等跨层实现/对标边固定由下层纯 ID 指向上层，上层不回写，按 [关系例外](entity-relations.md#例外与禁止)处理。

表中纯 ID 均指 [命名规范](naming-conventions.md#身份范围与限定引用) 定义的完整身份；限定符中的 `/` 不是本地文件路径。完整身份与实际文件链接必须一致，不能凭显示文字掩盖错链。既有裸 MS/API ID 的消歧和工具兼容按命名规范处理。

业务正文「依据与证据」优先使用来源身份：`- 来源身份：<仓库前缀>:<仓内路径>[#锚点]`。来源身份是治理令牌，不是 Markdown 链接或关系边；仓内路径必须落在该仓库 `{DOC_DIR}/knowledge/` 下。不得据此扩大业务正文引用白名单，也不写来源哈希、核验人、恢复性。章节或 overview 的依据放在对应事实处，同样不得指向 knowledge 外。

## 上游实体与目录宿主

首次定义在上层的实体，下层不建同 ID 的 reference 实体文件，不重复字段语义；目录宿主可留。首次定义层见 [治理规则](knowledge-governance.md#各层聚焦摘要)，实体落点与路径父级见 [知识布局](../references/knowledge-layout.md)。

## 读取与写入分离

技能可读取 solutions、阶段产物、联邦槽位等 knowledge 外源；写入 `knowledge/**` 的正文、链接、路径字面量及 frontmatter 外指须满足上表。读取外源不意味着可把源文档链接写入知识正文。`{DOC_DIR}/INDEX-GUIDE.md` 另受下一节约束。

## 层根索引引用

四层业务库的 `{DOC_DIR}/INDEX-GUIDE.md` 只引用该文档根内的 `knowledge/**`。不适用于元库根指南，也不适用于 `agent/knowledge/**`。

允许指向同一 `{DOC_DIR}/knowledge/**` 的 bundle-relative Markdown 链接。`docs-build:entity-index` 块内已有的 knowledge 链接保持原样。

禁止：

- Markdown 链接或路径字面量指向 knowledge 以外的文档，包括层根 README、DESIGN、index、TODO-LIST、knowledge-links、adr、阶段目录、ideas、联邦槽位、Agent 树、仓根配置和元库根指南
- 把只写在这些文档里的事实抄进指南

可以读取 knowledge 外文档。读取不产生链接、路径或转写。没有 knowledge 落点的小节写 `[未索引]`，原因写「不在 knowledge，本指南不引用」，不列出被排除文档的路径。

## 校验与违规修复

跨层 HTTP 使用统一生成函数，默认离线比对；清单解析与本机目标检查见 [联邦配置契约](federation-config.md)。

在已有修订授权内，可机械修复的库外/下层文档去链或改完整身份；跨层手写路径改为生成 HTTP，无 parent 则完整身份。身份、目标层或实体不明时停止受影响写入，列清单交用户确认。不得把 `/knowledge/...` 回退到下游 bundle。

无 parent 的跨层 HTTP 是确定性违规；已登记但目标暂不可读是待核实，不能据此判目标不存在。外库不可读时报告本地与跨库结果，完成边界见 [统一校验](knowledge-validation.md)；不能仅凭 URL 格式正确宣称内容已核实。
