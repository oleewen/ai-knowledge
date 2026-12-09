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
> **不分管**：首次定义层 → [semantics/governance/governance.md](../governance/governance.md)；关系 → [semantics/schema/relations.md](../schema/relations.md)；引用边界 → [semantics/linking/federation.md](../linking/federation.md)；ID 语法 `{TYPE}-{NAME}` → [semantics/governance/naming.md](../governance/naming.md)；路径树 → [layouts/knowledge/tree.md](../../layouts/knowledge/tree.md)。

## 知识库术语

| 术语 | 英文 | 定义 |
| --- | --- | --- |
| 单一事实源 | SSOT (Single Source of Truth) | 每个知识实体只在一处定义，其他地方通过 ID 引用。 |
| 联邦治理 | Federated Governance | 四层 parent（application→system→solution→company）；下级实现、上级索引与共性，蒸馏按层上收。 |
| 共享系统消费 | Shared System Consumption | PD 声明使用 SYS，治理归属保持唯一；语义与反向派生见 [关系模型](../schema/relations.md#共享系统消费)。 |
| 完整身份 | Qualified Identity | 区分局部 ID 与所属范围，按 [命名规范](../governance/naming.md#身份范围与限定引用) 解析；不是文件路径。 |
| 限界上下文 | Bounded Context | DDD 中明确边界的业务上下文，拥有统一语言与领域模型。 |
| 聚合根 | Aggregate Root | DDD 中聚合的根实体，保证聚合内一致性边界。 |
| 架构决策记录 | ADR (Architecture Decision Record) | 记录架构决策的上下文、决定与后果的文档。 |
| 业务架构 | BA (Business Architecture) | 业务能力目录 ∥ 域模型等；对应五视角 `business/`。 |
| 产品架构 | PA (Product Architecture) | 产品线/服务/模块等；对应五视角 `product/`。 |
| 应用架构 | AA (Application Architecture) | 解决方案/系统/应用/入口簇/接口；对应五视角 `application/`。 |
| 数据架构 | DA (Data Architecture) | 主数据域/存储/实体/表；对应五视角 `data/`。 |
| 技术架构 | TA (Technology Architecture) | 平台能力/技术服务/中间件绑定/组件；对应五视角 `technical/`。 |
| 五视角 | Five Perspectives | 业务 / 产品 / 应用 / 数据 / 技术 五个 `knowledge/<perspective>/` 目录；[INDEX-GUIDE.md](../../../INDEX-GUIDE.md) §4.1 亦称 **五架构视角**（同义，偏目录组织语境）。 |

## 实体缩写登记

本表唯一登记知识实体的 `hierarchy`、精确 `type`、`perspective` 与短义。仅实体缩写可作 ID 前缀；首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)，字面语法见 [命名规范](../governance/naming.md)。

| hierarchy | type | perspective | 短义 |
| --- | --- | --- | --- |
| VC | `Value Chain` | business | 价值链 |
| BD | `Business Domain` | business | 业务域 |
| CAP | `Business Capability` | business | 业务能力 |
| BL | `Business Line` | business | 业务线 |
| BS | `Business Service` | business | 业务服务 |
| PL | `Product Line` | product | 产品线 |
| SLN | `Solution` | application | 解决方案 |
| MDG | `Master Data Domain` | data | 主数据域 |
| TPL | `Technical Platform` | technical | 技术平台能力 |
| BSD | `Business Subdomain` | business | 业务子域 |
| BC | `Bounded Context` | business | 限界上下文 |
| AGG | `Aggregate` | business | 聚合根 |
| AB | `Ability` | business | 领域能力 |
| PD | `Product` | product | 产品服务 |
| PM | `Product Module` | product | 产品模块 |
| BP | `Business Process` | product | 业务流程 |
| BSP | `Business Subprocess` | product | 业务子流程 |
| FT | `Feature` | product | 功能点 |
| FR | `Functional Requirement` | product | 功能需求 |
| UC | `Use Case` | product | 用例 |
| BR | `Business Rule` | product | 业务规则 |
| SYS | `System` | application | 系统 |
| APP | `Application` | application | 应用 |
| MS | `Microservice` | application | 微服务 |
| DS | `Data Store` | data | 数据存储 |
| ENT | `Entity` | data | 数据实体 |
| TS | `Technical Service` | technical | 技术服务 |
| API | `API Endpoint` | application | 接口端点 |
| TBL | `Data Table` | data | 数据表 |
| MW | `Middleware Binding` | technical | 中间件绑定 |
| CMP | `Component` | technical | 关键组件 |

易混区分：`SYS` 又称应用服务；`APP` 按可部署启动单元识别，不能直接等同仓名；`MS` 是业务入口能力簇；`MW` 是实例级基础设施绑定；`MDG` 是逻辑模型与数据主权边界；`ENT` 表示实体/集合，`TBL` 表示物理表锚点。`AGG` 在本库登记为聚合根。

## 映射关系（常用）

动词、允许边、双向要求与废弃字段统一见 [实体关系模型](../schema/relations.md)。本节仅保留旧入口。

## 机器可读契约

> 机器规则以本 JSON 块为准；上方「实体缩写登记」表仅作人类可读解释，生成 `vocabulary.ttl` 只解析本块。

<!-- ai-knowledge:schema:vocabulary -->
```json
{
  "perspectives": [
    "business",
    "product",
    "application",
    "data",
    "technical"
  ],
  "layers": [
    "company",
    "solution",
    "system",
    "application"
  ],
  "types": [
    {
      "hierarchy": "VC",
      "type": "Value Chain",
      "perspective": "business",
      "layer": "company",
      "label": "价值链"
    },
    {
      "hierarchy": "BD",
      "type": "Business Domain",
      "perspective": "business",
      "layer": "company",
      "label": "业务域"
    },
    {
      "hierarchy": "CAP",
      "type": "Business Capability",
      "perspective": "business",
      "layer": "company",
      "label": "业务能力"
    },
    {
      "hierarchy": "BL",
      "type": "Business Line",
      "perspective": "business",
      "layer": "company",
      "label": "业务线"
    },
    {
      "hierarchy": "BS",
      "type": "Business Service",
      "perspective": "business",
      "layer": "solution",
      "label": "业务服务"
    },
    {
      "hierarchy": "BC",
      "type": "Bounded Context",
      "perspective": "business",
      "layer": "system",
      "label": "限界上下文"
    },
    {
      "hierarchy": "AGG",
      "type": "Aggregate",
      "perspective": "business",
      "layer": "system",
      "label": "聚合根"
    },
    {
      "hierarchy": "AB",
      "type": "Ability",
      "perspective": "business",
      "layer": "system",
      "label": "领域能力"
    },
    {
      "hierarchy": "BSD",
      "type": "Business Subdomain",
      "perspective": "business",
      "label": "业务子域",
      "levels": [
        {
          "level": 1,
          "layer": "company"
        },
        {
          "level": 2,
          "layer": "solution"
        },
        {
          "level": 3,
          "layer": "system"
        }
      ]
    },
    {
      "hierarchy": "PL",
      "type": "Product Line",
      "perspective": "product",
      "layer": "solution",
      "label": "产品线"
    },
    {
      "hierarchy": "PD",
      "type": "Product",
      "perspective": "product",
      "layer": "solution",
      "label": "产品服务"
    },
    {
      "hierarchy": "BP",
      "type": "Business Process",
      "perspective": "product",
      "layer": "solution",
      "label": "业务流程"
    },
    {
      "hierarchy": "BSP",
      "type": "Business Subprocess",
      "perspective": "product",
      "layer": "solution",
      "label": "业务子流程"
    },
    {
      "hierarchy": "PM",
      "type": "Product Module",
      "perspective": "product",
      "layer": "system",
      "label": "产品模块"
    },
    {
      "hierarchy": "FT",
      "type": "Feature",
      "perspective": "product",
      "layer": "system",
      "label": "功能点"
    },
    {
      "hierarchy": "FR",
      "type": "Functional Requirement",
      "perspective": "product",
      "layer": "system",
      "label": "功能需求"
    },
    {
      "hierarchy": "UC",
      "type": "Use Case",
      "perspective": "product",
      "layer": "system",
      "label": "用例"
    },
    {
      "hierarchy": "BR",
      "type": "Business Rule",
      "perspective": "product",
      "layer": "system",
      "label": "业务规则"
    },
    {
      "hierarchy": "SLN",
      "type": "Solution",
      "perspective": "application",
      "layer": "solution",
      "label": "解决方案"
    },
    {
      "hierarchy": "SYS",
      "type": "System",
      "perspective": "application",
      "layer": "system",
      "label": "系统"
    },
    {
      "hierarchy": "APP",
      "type": "Application",
      "perspective": "application",
      "layer": "system",
      "label": "应用"
    },
    {
      "hierarchy": "MS",
      "type": "Microservice",
      "perspective": "application",
      "layer": "system",
      "label": "微服务"
    },
    {
      "hierarchy": "API",
      "type": "API Endpoint",
      "perspective": "application",
      "layer": "application",
      "label": "接口端点"
    },
    {
      "hierarchy": "MDG",
      "type": "Master Data Domain",
      "perspective": "data",
      "layer": "solution",
      "label": "主数据域"
    },
    {
      "hierarchy": "DS",
      "type": "Data Store",
      "perspective": "data",
      "layer": "system",
      "label": "数据存储"
    },
    {
      "hierarchy": "ENT",
      "type": "Entity",
      "perspective": "data",
      "layer": "system",
      "label": "数据实体"
    },
    {
      "hierarchy": "TBL",
      "type": "Data Table",
      "perspective": "data",
      "layer": "application",
      "label": "数据表"
    },
    {
      "hierarchy": "TPL",
      "type": "Technical Platform",
      "perspective": "technical",
      "layer": "company",
      "label": "技术平台能力"
    },
    {
      "hierarchy": "TS",
      "type": "Technical Service",
      "perspective": "technical",
      "layer": "solution",
      "label": "技术服务"
    },
    {
      "hierarchy": "MW",
      "type": "Middleware Binding",
      "perspective": "technical",
      "layer": "application",
      "label": "中间件绑定"
    },
    {
      "hierarchy": "CMP",
      "type": "Component",
      "perspective": "technical",
      "layer": "application",
      "label": "关键组件"
    }
  ]
}
```
