---
id: "knowledge-glossary"
title: "全局术语表"
version: "0.4.0"
status: "draft"
created: "2025-03-13"
updated: "2026-10-28"
tags: ["glossary", "terminology", "governance"]
---

# 全局术语表

> **定位**：词义、别名、易混区分与实体 `hierarchy` / `type` / `perspective` 登记的唯一真源。
> **不分管**：首次定义层 → [modules/knowledge/ontology/model/contracts/governance.md](governance.md)；关系 → [modules/knowledge/ontology/model/contracts/relations.md](relations.md)；引用边界 → [modules/knowledge/federation/contracts/federation.md](../../../federation/contracts/federation.md)；ID 语法 `{TYPE}-{NAME}` → [modules/knowledge/instance/contracts/identity.md](../../../instance/contracts/identity.md)；路径树 → [modules/knowledge/instance/contracts/storage.md](../../../instance/contracts/storage.md)。

## 知识库术语

| 术语 | 英文 | 定义 |
| --- | --- | --- |
| 单一事实源 | SSOT (Single Source of Truth) | 每个知识实体只在一处定义，其他地方通过 ID 引用。 |
| 联邦治理 | Federated Governance | 四层 parent（application→system→business→enterprise）；下级实现、上级索引与共性，蒸馏按层上收。 |
| 共享系统消费 | Shared System Consumption | PD 声明使用 SYS，治理归属保持唯一；语义与反向派生见 [关系模型](relations.md#共享系统消费)。 |
| 完整身份 | Qualified Identity | 区分局部 ID 与所属范围，按 [命名规范](../../../instance/contracts/identity.md#身份范围与限定引用) 解析；不是文件路径。 |
| 限界上下文 | Bounded Context | DDD 中明确边界的业务上下文，拥有统一语言与领域模型。 |
| 聚合根 | Aggregate Root | DDD 中聚合的根实体，保证聚合内一致性边界。 |
| 架构决策记录 | ADR (Architecture Decision Record) | 记录架构决策的上下文、决定与后果的文档。 |
| 业务架构 | BA (Business Architecture) | 业务能力目录 ∥ 域模型等；对应五视角 `business/`。 |
| 产品架构 | PA (Product Architecture) | 产品线/服务/模块等；对应五视角 `product/`。 |
| 应用架构 | AA (Application Architecture) | 解决方案/系统/应用/入口簇/接口；对应五视角 `application/`。 |
| 数据架构 | DA (Data Architecture) | 主数据域/存储/实体/表；对应五视角 `data/`。 |
| 技术架构 | TA (Technology Architecture) | 平台能力/技术服务/中间件绑定/组件；对应五视角 `technical/`。 |
| 五视角 | Five Perspectives | 业务 / 产品 / 应用 / 数据 / 技术 五个 `knowledge/<perspective>/` 目录；[INDEX-GUIDE.md](../../../../../../INDEX-GUIDE.md) §4.1 亦称 **五架构视角**（同义，偏目录组织语境）。 |

## 实体缩写登记

本表登记现行 v2 知识实体的 `hierarchy`、精确 `type`、`perspective` 与短义。仅实体缩写可作 ID 前缀；首次定义层见 [治理规则](governance.md#各层聚焦摘要)，字面语法见 [命名规范](../../../instance/contracts/identity.md)。

| hierarchy | type | perspective | 短义 |
| --- | --- | --- | --- |
| VC | `Value Chain` | business | 价值链 |
| VS | `Value Stream` | business | 价值流；内嵌 VSS 阶段 |
| BD | `Business Domain` | business | 业务域 |
| BSD | `Business Subdomain` | business | 业务子域（L1 起逐级细分） |
| EC | `Enterprise Capability` | business | 企业能力 |
| BR | `Business Rule` | business | 业务规则 |
| BE | `Business Event` | business | 业务事件 |
| BO | `Business Object` | business | 业务对象（仅业务层） |
| BU | `Business Unit` | business | 业务单元（企业组织与经营单元） |
| DC | `Domain Capability` | business | 领域能力 |
| BS | `Business Solution` | business | 业务解决方案（Business Solution） |
| SCN | `Business Scenario` | business | 业务场景（Business Scenario） |
| BP | `Business Process` | business | 业务流程；内嵌 ST 步骤 |
| ACT | `Business Activity` | business | 业务活动 |
| RR | `Responsibility Role` | business | 职责角色（Responsibility Role） |
| BI | `Business Identity` | business | 业务身份契约 |
| PD | `Product` | product | 系统层产品，与 SYS 一一对应 |
| DD | `Data Domain` | data | 数据域（取代 MDG） |
| BC | `Bounded Context` | business | 限界上下文 |
| AGG | `Aggregate` | business | 聚合根 |
| DE | `Domain Entity` | business | 领域实体 |
| VO | `Value Object` | business | 值对象 |
| DMS | `Domain Service` | business | 按需建档的跨对象判断或运算 |
| AB | `Aggregate Behavior` | business | 聚合行为 |
| EVT | `Domain Event` | business | 领域事件 |
| PM | `Product Module` | product | 产品模块；直接归属 PD |
| FT | `Feature` | product | 功能特性 |
| PL | `Product Line` | product | 产品线，含技术服务型产品线 |
| UC | `Use Case` | product | 用例；多对多承接 ACT |
| SR | `System Rule` | product | 系统规则 |
| SYS | `System` | application | 系统 |
| SC | `System Capability` | application | 系统能力 |
| APP | `Application` | application | 应用 |
| MS | `Microservice` | application | 微服务 |
| DS | `Data Store` | data | 数据存储 |
| ENT | `Entity` | data | 数据实体 |
| AC | `Application Capability` | application | 应用能力 |
| AS | `Application Service` | application | 应用服务，按操作记录执行 |
| API | `API Endpoint` | application | HTTP、RPC、消息或任务等交互入口 |
| TBL | `Data Table` | data | 物理表 |
| PDS | `Physical Data Structure` | data | 非表物理数据结构 |
| TC | `Technical Capability` | technical | 技术能力（仅企业定义，可多级分解） |
| MW | `Middleware` | technical | 中间件绑定 |
| CMP | `Component` | technical | 组件 |

**现行 v2 模型共 44 类**，企业 9、业务 9、系统 17、应用 9。阶段 FR 与治理记录 ASSESSMENT、GAP、ADR 不计入实体目录。VSS、ST、EP、EXT 和身份值对象是宿主内嵌或值概念，不是独立实体；BSP、ROLE、TPL、TS、MDG、CAP、BL、SLN 只作只读迁移输入或历史说明，不是目标类型。

### 隔离候选术语

[三版对照](governance.md#隔离候选的分类与迁移)给出首次定义层和迁移消费者。以下补充仅适用于 `definitions-2`，不向 v2 注册前缀。

- **EP 可扩展能力点**归属一个 DC，定义允许变化的契约，自身无默认实现。**EI 扩展实现**（ExtensionInstance）只实现一个 EP。两者都是业务视角的独立实体。
- **活动位置**是 BP 内对 ACT 的一次引用，以局部标识区分重复出现的活动。ST 仅作旧版迁移输入。
- **DB 逻辑数据库**沿用旧系统 DS 的逻辑存储含义。**DS 数据结构**表示应用层的表和非表结构，TBL 仅为子类型，PDS 不再单列。

## 映射关系（常用）

动词、允许边、双向要求与废弃字段统一见 [实体关系模型](relations.md)；本节不重复。

## 退役身份与拒收

- `BS` 目标含义为 Business Solution；旧 `BS=Business Scenario` 的输入须按来源版本核实并映射为 `SCN`，不得双写或保留别名。
- 业务场景统一使用 `SCN`（Business Scenario）；旧业务服务不得自动解释为 BS 或 SCN。旧 `BSP`、`ROLE`、`UR`、`TPL`、`TS`、`MDG` 只按迁移语义逐项核实。
- `BO` 仅在业务层定义，无 L1/L2 跨层身份；`TC` 仅在企业层定义，可多级分解但深度与库层无关。
- 独立 `TS` 与 `TPL` 已取消；`MDG` 由 `DD` 取代；旧 `BO-L*`、`TC-L*`、`TS`、`TPL`、`MDG`、`CAP`、`BL`、`SLN`、`ROLE`、`UR`、`BSP` 均不作为目标实体登记。
- 旧身份冲突、歧义前缀或无法核实的引用必须报告歧义并阻止切换，禁止按前缀批量替换；已核实迁移保留稳定映射与引用。

## 机器可读契约

> 现行 v2 机器规则以 [schema.json](../schemas/schema.json) 为准；上方「实体缩写登记」表仅作人类可读解释。
