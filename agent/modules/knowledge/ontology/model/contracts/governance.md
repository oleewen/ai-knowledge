# 知识库治理规则

> **定位**：四层职责、实体首次定义层、层间基数与事实所有权冲突处理的唯一真源。字段必填性见五视角 meta；关系见 [modules/knowledge/ontology/model/contracts/relations.md](relations.md)；引用见 [modules/knowledge/federation/contracts/federation.md](../../../federation/contracts/federation.md)；联邦配置见 [modules/knowledge/federation/contracts/federation.md](../../../federation/contracts/federation.md)。组件入口见 [README.md](../README.md)。

**最后更新**：2026-12-07

## 使命

使架构决策透明、一致、可追溯；同一事实只维护一处正文。

## 四层职责边界

| 层级 | 治理对象 | 本层职责 | 不负责 |
| --- | --- | --- | --- |
| 企业 | 企业整体 | 明确价值链 VS/阶段、业务域、能力、业务解决方案 BS、身份契约 BI、技术能力 TC 与准入标准 | 不写单系统、单应用实现；不直接管理 SYS |
| 业务 | 一个业务解决方案 BS（最多一个逻辑库） | 明确场景、流程、活动、职责、对象、规则、事件、产品 PD 与数字化要求 | 不首次定义 SYS；不写系统、应用实现 |
| 系统 | 一个主产品对应的系统 | 明确产品模块、限界上下文、聚合、领域模型、规则 SR、用例、系统能力、数据域 DD/存储/实体 | 不重定义上游；不首次定义 API、TBL、MW、CMP |
| 应用 | 一个可部署启动的应用实现 | 承接 SDX 交付，维护该应用的微服务 API、API 处理过程、物理表；按需维护中间件绑定与组件 | 不首次定义 APP、MS；不写方案、系统、产品模块 |

跨层不得重复定义字段语义。阶段目录、槽位与流水线见 [知识布局](../../../instance/contracts/storage.md)，不在本文维护第二套路径表。

**联邦**：parent 仅允许 `application → system → business → enterprise`，每个子库只有一个相邻父库；企业不直管系统。蒸馏按层上收，禁止默认跳层。

治理归属与业务消费分开：PD 可消费其他解决方案治理的 SYS，唯一 parent 不变；消费声明由 PD 维护，BS 汇总，反向消费视图派生。消费不赋予写权限，不复制 SYS，也不替代 SYS 原有对标关系。关系语义见 [实体关系模型](relations.md#共享系统消费)，定位见 [联邦配置](../../../federation/contracts/federation.md)。

**基数**：一个 BS 最多对应一个逻辑业务库，每个业务库唯一对应一个 BS；BS 可跨域组合能力，每个 DC 唯一归属 BD 或 BSD，沿 parent 主链追到 EC，额外支撑不改变归属，见[能力扩展契约](../../../federation/contracts/capability-extensions.md)。每个 PD 唯一归属一个 BS，一个 BS 可有多个 PD。每个 SYS 唯一对标一个主产品，一个 PD 可由零到多个 SYS 实现；BS 与 EC、BU 与 BD 多对多；企业组织调整不新建 BS。

“多个”表示允许多条，不统一要求至少两个；最低数量仍按必填规则确定。初始化模板的占位不计为已核实业务实体。

MS 必须且只能归属一个 APP，API 必须且只能归属一个 MS；APP 可含多个 MS，MS 可含多个 API。APP 按可部署启动单元识别，不按运行实例拆分。身份的唯一范围与解析见 [命名规范](../../../instance/contracts/identity.md#身份范围与限定引用)，不得从使用关系推导所有权。

产品模块到上下文、聚合根、微服务的导航按标准关系链表达，不在产品模块正文复制第二套归属关系；关系见[实体关系模型](relations.md)。

## 各层聚焦摘要

**首次定义**指治理语义、字段口径和上游主定义所在层。下游承接实现映射与物理锚点；上层实体不建下层 reference 文件，宿主目录可留。跨层时上层不回写、不在正文点名下层首次定义实体（`PD.uses_to` SYS 除外）；由下层单侧指向上层。引用形态见 [引用规范](../../../federation/contracts/federation.md)；回写禁则见 [关系模型](relations.md#动词与双向要求)。

嵌套 `ontology` 中，`version: 1` 表示文件格式。模型用独立的 `model_version` 标识。正式写入只用 `v2`（43 类），禁止双写。BS、BR、DD、BSD-L2 缺少模型版本或版本未知时停止判定。其余未换义类型保留原有读取方式。

迁移读取用 `model_version: v1`（40 类）。校验报告保留旧 ID、类型、视角和定义层，标记只读并阻止构建。旧 BS 的板块、场景和服务按原 type 区分，旧 BR 属系统产品视角。文件不自动改名或写入目标图。

| 首次定义层 | 实体 |
| --- | --- |
| 企业 enterprise | VC、VS、BD、BSD（含 L1、L2）、EC、BU、BS、BI、TC |
| 业务 business | DC、SCN、BP、ACT、RR、BO、BR、BE、PD |
| 系统 system | BC、AGG、AB、DE、VO、DMS、EVT、PM、FT、FR、UC、SR、SYS、SC、APP、MS、DD、DS、ENT |
| 应用 application | AC、API、TBL、PDS、MW、CMP |

### 企业层

以 VC、VS、BD、BSD（含 L1、L2）、EC、BU、BS、BI、TC 明确企业价值链/流、业务域、能力、业务解决方案、身份契约与技术能力；企业保留平台准入和例外决策权。产品视角只放企业产品标准；应用与数据视角无首次定义实体。各层目录见 [知识布局](../../../instance/contracts/storage.md)。

### 业务层

一个业务解决方案 BS 最多对应一个业务库。业务层明确 SCN、BP/ST、ACT、RR、BO、BR/BE、PD 与数字化要求；共享的九类业务实体由责任归属确定唯一主定义 BS，跨方案只引用或扩展局部语义。PD 的 `uses_to` SYS 消费声明独立维护；具体见 [关系模型](relations.md#例外与禁止)。

### 系统层

多个系统可以实现同一个产品。系统层明确系统覆盖的 BC、AGG、DE、VO、DMS、AB、EVT、PM、FT、FR、UC、SR、SYS、SC、APP、MS、DD、DS、ENT。产品模块、限界上下文、聚合根、微服务按标准关系链导航，不复制直接归属。不复制上层实体；BSD-L2 可作目录宿主，DD 在系统层主定义。需求分析从原始输入开始，不要求先有 SOLUTION。

### 应用层

承接 SDX 交付与一个可部署启动的 APP，维护其微服务 API、API 处理过程、物理表、中间件绑定与组件。APP 不按环境运行实例拆分。业务、产品视角无首次定义实体；本层需求分析同样可从原始输入开始。overview、章节归档与上行目标见 [overview 规范](../../../instance/contracts/overview.md)和 [知识布局](../../../instance/contracts/storage.md)。

## 按事实所有权处理冲突

冲突按事实所有权处理，不以层级高低决定一方覆盖另一方。

| 对象 | 主定义与同步边界 |
| --- | --- |
| 已核实的实现现状 | 由相应下游事实源维护；上层摘要不得把实际未达标写成已达标 |
| 实体定义与字段口径 | 由首次定义层维护；下游实现差异不自动改写上游主定义 |
| 现行企业标准 | 由公司对应主定义维护；下游差异不自动修改或降低标准 |

发现偏离时，同时保留已核实现状与适用标准，显式记录差异及影响；按既有流程确认整改、限定范围的例外或标准修订。待决项保持待决，已有实现不等于例外获批。

有持久后果的技术或架构决定复用 [ADR 约定](../../../../sdx/decision/contracts/adr.md)，业务决定按原业务流程处理。业务 knowledge 正文只摘录已确认的决策要点，引用仍遵守 [引用规范](../../../federation/contracts/federation.md)，不直接链接 ADR。

## 实体事实与章节摘要

实体正文拥有 ID、属性和关系等结构化事实；视角章节负责解释、上下文与引用。章节内的编号、属性或关系表是实体的派生摘要，不形成第二份主定义。

涉及结构化事实变化时，先在首次定义层核实并更新实体，再同步受影响章节。纯解释且与现有实体一致时，无需重新构建实体。来源优先或目标优先的归档策略不能绕过这一边界；overview 候选不自动成为已确认事实。

实体更新与章节同步分别报告完成状态。未同步的摘要必须可定位、可追踪；全部受影响内容核验并获用户确认前，不将整项交接视为闭合。知识正文的引用仍遵守 [引用规范](../../../federation/contracts/federation.md)，流程记录不写入知识正文。

来源与派生实体/章节的持久关联遵 [知识证据契约](../../../instance/contracts/okf.md#来源核对)。来源变化只触发待复核，不自动证明旧结论错误；会话记录与 TODO 不能替代证据登记。

## 身份迁移与删除

实体允许删除，历史正文仅通过 Git 查找，不要求另存退役实体或永久别名。API 换 MS、MS 换 APP 及实体 ID 变更均视为身份迁移；影响范围包含完整身份随之前缀变化的下属实体。

1. 列出旧/新完整身份及有效关系、章节摘要、导航和派生事实的影响范围。纯目录移动不代表迁移已完成。
2. 先完成有效依赖的迁移或解除；业务关系改变须有明确依据与授权，不能为消除断链自动删边。有效派生事实须迁移依据、独立复核或撤回，不能仅标待复核就算解除依赖。
3. 相关外库不可读、身份不明或检查范围不完整时，报告待核实，不关闭依赖该检查的删除或迁移；完成条件见 [统一校验](../../../../platform/validation/contracts/quality.md)。
4. 获得针对具体对象的删除确认后，移除旧实体并复核引用。历史证据登记保留原身份与内容指纹，不属于有效业务引用；恢复能力按 [证据契约](../../../instance/contracts/okf.md#来源核对) 单独核实。

未提交内容允许作为来源，但指纹不能恢复正文；没有匹配且可达的 Git 历史版本时不得承诺可恢复。不自动 commit、push 或创建源正文历史副本。

## 核心映射（5A 方向）

5A 短义及视角对应见 [术语表](glossary.md#知识库术语)；关系方向、双向要求与例外见 [实体关系模型](relations.md)。

### 5A ↔ 五视角层级

各视角字段分别见 [业务](../../../instance/contracts/perspective-meta.md#业务视角)、[产品](../../../instance/contracts/perspective-meta.md#产品视角)、[应用](../../../instance/contracts/perspective-meta.md#应用视角)、[数据](../../../instance/contracts/perspective-meta.md#数据视角)、[技术](../../../instance/contracts/perspective-meta.md#技术视角)。细则见链接目标，本节不重复实体链。

## 业务 knowledge 引用边界

允许目标、跨层形态、读写分离及违规处理见 [业务 knowledge 引用规范](../../../federation/contracts/federation.md)。四层 `{DOC_DIR}/INDEX-GUIDE.md` 只引用该文档根内的 `knowledge/**`，见该规范「层根索引引用」。`knowledge-links.yaml` 字段、工作区路径、HTTP 生成与离线校验见 [联邦配置契约](../../../federation/contracts/federation.md)。细则见链接目标，本节不重复。

## 机器可读契约

> 机器规则以 [schema.json](../schemas/schema.json) 为准；上方「基数」「四层职责」等散文仅作人类可读解释。
