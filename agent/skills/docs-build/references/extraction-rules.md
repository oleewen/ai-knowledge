# 五视角提取规则

只基于 `{DOC_DIR}/knowledge/**` 的已归档章节、实体和视角 README 定位事实；未归档的 `knowledge/overview/**` 不能作为构建依据。原始资料目录 `solutions/`、`ideas/`、`analysis/`、`features/`、`requirements/` 等只通过 [docs-extract](../../docs-extract/SKILL.md) 进入 overview，再由 [docs-archive](../../docs-archive/SKILL.md) 归档到 knowledge。先读当前视角对应节与 [perspective-meta](../../../modules/knowledge/instance/contracts/perspective-meta.md)，再用 [governance.md](../../../modules/knowledge/ontology/model/contracts/governance.md) 确定本层职责。

| 视角 | 字段真源 | 本节关注 |
| --- | --- | --- |
| [应用](#1-应用视角application) | [perspective-meta.md § 应用视角](../../../modules/knowledge/instance/contracts/perspective-meta.md#应用视角) | 运行边界、宿主聚类、四类 API |
| [数据](#2-数据视角data) | [perspective-meta.md § 数据视角](../../../modules/knowledge/instance/contracts/perspective-meta.md#数据视角) | 数据主权、数据源、物理表身份 |
| [业务](#3-业务视角business) | [perspective-meta.md § 业务视角](../../../modules/knowledge/instance/contracts/perspective-meta.md#业务视角) | 业务边界与领域模型证据 |
| [产品](#4-产品视角product) | [perspective-meta.md § 产品视角](../../../modules/knowledge/instance/contracts/perspective-meta.md#产品视角) | 产品链、流程链与用户场景 |
| [技术](#5-技术视角technical) | [perspective-meta.md § 技术视角](../../../modules/knowledge/instance/contracts/perspective-meta.md#技术视角) | 技术准入、绑定、关键依赖 |

关系字段按当前 meta 与治理规则核对；已知冲突处理见 [builtin-config.md](builtin-config.md)。本文件只说明如何从已归档 knowledge 中提取，不复制原始资料处理流程。

## 1. 应用视角（Application）

由 `INDEX-GUIDE.md` 定位当前层 `knowledge/application/**` 路径，事实只读已归档章节、实体和台账；不得回读代码、Maven 模块或原始应用清单来补造实体。

### SLN（解决方案层级）

从 knowledge 的解决方案边界章节和已登记实体识别一仓一 SLN，并核实 PL 与 BP。方案层不首次定义 SYS，也不回写其归属/对标反向边；PD 可单侧声明消费 SYS，SLN 只汇总，见 [共享系统消费](../../../modules/knowledge/ontology/model/contracts/relations.md#共享系统消费)。

### SYS（系统层级）

从 knowledge 的系统边界章节和已登记实体确认 SYS；不能仅凭目录名或仓库名推断。SYS 对标 PD、实现 SLN；不绕过 PD 声明 MDG/TS 使用边。

### APP（应用层级）

从 knowledge 已归档的应用架构章节、应用实体和启动单元摘要识别；缺少启动单元证据时列待确认，不把 Maven 模块当 APP。

### MS（微服务层级）

从 knowledge 已归档的 API 宿主摘要和实体关系聚类；别名取 SimpleName 去业务无关后缀（如 Api、ApiImpl、Controller）。同义宿主合并须有实现对应证据；同模块可有多个宿主 MS。禁止直接用 Maven 模块名或包名尾段替代 MS 身份。每个 MS 的所属 APP 必须唯一且已核实。

### API（接口层级）

从 knowledge 已归档的接口条目和四类入口摘要核实；未发现的类型如实说明，不补造。每条 API 的 `implements_to` 指向唯一已核实 MS，完整身份按 [APP/MS/API 规则](../../../modules/knowledge/instance/contracts/identity.md#身份范围与限定引用) 确定；别名以 `{MS别名}.` 开头，不能替代身份。

| 类型 | 已归档 knowledge 线索 | 边界与详细说明 |
| --- | --- | --- |
| Dubbo | 接口实体、Provider 关系或接口章节 | 只提 Provider；接口全名与协议可选 |
| HTTP | 接口实体、HTTP 方法/路径或网关摘要 | 核实类与方法的组合路径；HTTP 方法/路径可写详细说明 |
| MQ | Consumer 实体或消息监听摘要 | 提 Consumer，不提 Producer；同一 Consumer 多 Tag 仍一条 API；别名 `{MS别名}.on{Topic简写}` |
| Job | Job 实体、调度摘要或 handler 说明 | 别名 `{MS别名}.job{HandlerAlias}`；handler、Cron 可写详细说明 |

宿主、模块、方法签名与入口类型属于详细说明；可选字段缺失不自动判失败。缺 MS 或其 APP 归属则列待确认，不就近猜父级。MS/API 的裸 ID 重名须按完整身份消歧；旧工具尚未支持时停止相关自动写入，不为了通过旧校验擅自改名。

## 2. 数据视角（Data）

只读 `knowledge/data/**` 中已归档的主数据划分、数据源配置摘要、实体关系和物理表目录；不得回读 DDL、Mapper XML 或原始存储盘点补造实体。

### MDG（主数据域层级）

依据 knowledge 中已归档的解决方案数据主权划分识别；可有多个 MDG；不以 MDG 代替 DS 或 ENT。使用关系按治理对标 PD。

### DS（数据源层级）

从 knowledge 数据章节中的数据源摘要识别逻辑存储，核实所属 MDG。存储类型、配置键、事务摘要可写详细说明；不抄凭据，不读取原始配置文件。

### ENT（实体层级）

从 knowledge 已归档的实体关系、表映射摘要和物理表目录识别。相同物理表的类合并一个 ENT；先区分数据源，不能只按表名合并。禁止用包名或 Mapper 类名代替实体身份。

### TBL（数据表层级）

从 knowledge 已归档的物理表目录和实体关系提取，一表一 TBL；必须明确 ENT 归属，不凭原始 DDL 自行补表。

## 3. 业务视角（Business）

只读 `knowledge/business/**` 中已归档的业务章节、领域模型和实体关系；不得回读原始需求、PRD 或分析材料补造父级。

### VC（价值链层级）

从 knowledge 已归档的公司业务章节识别；解决方案只引用公司 VC，不在本层重复定义。

### BD（业务域层级）

从 knowledge 已归档的域架构章节识别；解决方案以已登记的 BSD-L2、BL、BS 关系为准，不把原始材料中的业务线名称当实体。

### BSD（业务子域层级）

从 knowledge 已归档的业务域划分和实体关系识别。与企业域、产品、应用映射时只使用已归档关系；缺失或冲突时保留待确认。

### BL（业务线层级）

从 knowledge 已归档的公司业务线实体识别；核实与 BSD-L1 的一对一映射，不当作域模型链的父级。

### BS（业务服务层级）

从 knowledge 已归档的解决方案业务服务实体识别；核实与 BSD-L2 的一对一映射，不以技术接口充当 BS。

### BC（限界上下文层级）

从 knowledge 已归档的模型边界和上下文实体识别，归属 BSD-L3；不直接挂 BSD-L2，不按 Maven 模块机械生成 BC，也不将单个上下文包拆为多个 BC。

### AGG（聚合层级）

从 knowledge 已归档的聚合根和一致性边界证据识别；无聚合根依据时列待补充，不造 AGG。不变量可写详细说明。

### AB（聚合边界层级）

从 knowledge 已归档的聚合入口与生命周期边界识别，归属 AGG；能力概述可写详细说明。

## 4. 产品视角（Product）

只读 `knowledge/product/**` 中已归档的产品章节、流程实体和已核实业务/应用 ID；技术操作本身不等于用户功能或用例。

### PL（产品线层级）

从 knowledge 已归档的解决方案产品线实体识别，核实公司 BL 映射。目标用户可写详细说明。

### PD（产品服务层级）

从 knowledge 已归档的产品架构、交付边界和 PD 实体识别，归属 PL 并一对一映射 BS。PD 首次定义在解决方案；不在公司、系统、应用重复落文件。

### BP（业务流程层级）

从 knowledge 已归档的解决方案主业务流程识别，一个 SLN 一条 BP；implements_to 为 SLN，不混入产品组成链。

### BSP（业务子流程层级）

从 knowledge 已归档的主流程子流程实体识别，同时核实 parent BP 与 implements_to PD。core/branch/exception 分类可写详细说明。

### PM（产品模块层级）

从 knowledge 已归档的产品功能分解和模块实体识别，核实所属 PD；不直接挂 PL，不跨系统关联 PD。模块依赖在已读证据支持时记录，对端 depended_by 与 depends_to 对称。

### FT（功能特性层级）

从 knowledge 已归档的用户操作、接口能力和 FT 实体提炼，归属 PM；技术实现细节不是 FT。验收标准可写详细说明。

### FR（功能需求层级）

从 knowledge 已归档的 FT 下需求条目和 FR 实体提取；UC/BR 必须经 FR 归属，不能直挂 FT。

### BR（业务规则层级）

从 knowledge 已归档的需求约束和 BR 实体提取，implements_to 指向 FR；不凭经验编造规则。

### UC（用例层级）

从 knowledge 已归档的用户场景和 UC 实体识别，implements_to 指向 FR；单一技术操作不自动形成 UC。

## 5. 技术视角（Technical）

只读 `knowledge/technical/**` 中已归档的准入、技术选用、部署绑定和关键依赖清单；默认未选 technical 时先收口范围。

### TPL（技术平台层级）

从 knowledge 已归档的公司技术准入实体识别；平台能力与产品/应用实现分开，不建 APP↔TPL 直连。

### TS（技术服务层级）

从 knowledge 已归档的解决方案技术选用及例外实体识别，归属 TPL；使用边按治理指向 PD。

### MW（中间件绑定）

从 knowledge 已归档的数据源、缓存、MQ Topic/Group、注册配置等部署绑定实体识别；不是 MS/API 宿主类。Consumer 类仍归 API，绑定配置归 MW。

### CMP（组件）

从 knowledge 已归档的组件实体和已确认 allowlist 提取关键依赖；核实 MW 归属与 Maven 坐标。禁止凭原始依赖清单全量生成 CMP 或建立 APP↔CMP 直连。

## 跨视角依赖

合法边与双向规则见 [modules/knowledge/ontology/model/contracts/governance.md](../../../modules/knowledge/ontology/model/contracts/governance.md)、[modules/knowledge/ontology/model/contracts/glossary.md](../../../modules/knowledge/ontology/model/contracts/glossary.md#映射关系常用)。同层链接留在 knowledge 内；范围外反向边只列依赖，不扩写。

有 parent 的上层实体链接由 `knowledge_validation.links.cross_layer_href(start_doc_root, id, path_parent=...)` 生成；输入为当前文档根、已核实 ID 与必要父链。无可用 HTTP 时仅按引用规范允许的情形保留完整身份；配置无效或身份/层/实体不明时报错澄清，不手拼 URL。无 parent 与指向下层时均只写完整身份。该现有函数尚未接入限定身份时，不把含 `/` 的身份当作路径或已支持参数传入；受影响生成保持待实现，不降级为有歧义的裸 ID。

## 通用字段说明

正式实体遵 [modules/knowledge/instance/contracts/okf.md](../../../modules/knowledge/instance/contracts/okf.md) 的九字段 frontmatter、与 title 一致的 H1（前置 MD025 单行豁免）及四个中文 H2；关系、业务属性、证据分别进入对应正文。可用 [entity-template.md](../assets/entity-template.md)，替换全部占位并填写已核实内容。

路径契约见 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md)。推导落点用 `knowledge_validation.document.entity_relpath(...)`，父链来自已核实关系与宿主目录，不用 EXAMPLE 回退。

[knowledge-schema-template.json](../assets/knowledge-schema-template.json) 仅保留可编程消费的字段样例，不是落盘 JSON schema，也不是批量实体集合模板。
