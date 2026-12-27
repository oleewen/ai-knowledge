---
type: Documentation
title: 业务架构
---
# 业务架构

[返回 · 企业知识库](../README.md)

**本层 SSOT**：VC / VS / BD / BSD / EC / BU / BS / BI。台账 [实体](#实体)；字段 [business-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#业务视角)。

目录与阅读顺序见本页。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 业务概述 | [chapters/business-overview.md](chapters/business-overview.md) | 背景、目标与范围 |
| 业务域划分 | [chapters/business-domain-division.md](chapters/business-domain-division.md) | BD 与各级 BSD |
| 商业模式 | [chapters/business-model.md](chapters/business-model.md) | 画布与收支 |
| 价值链 | [chapters/business-value-chain.md](chapters/business-value-chain.md) | 价值创造与壁垒 |
| 组织角色 | [chapters/business-roles-and-organization.md](chapters/business-roles-and-organization.md) | 干系人与协作 |
| 业务能力 | [chapters/business-capability.md](chapters/business-capability.md) | 能力框架与成熟度 |
| 业务身份契约 | [chapters/business-identity.md](chapters/business-identity.md) | 订单交接、补齐与判等 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | VC | VC-EXAMPLE | 示例价值链 | [VC/VC-EXAMPLE.md](VC/VC-EXAMPLE.md) |
| L2 | VS | VS-PURCHASE | 购买到收货 | [VS/VS-PURCHASE.md](VS/VS-PURCHASE.md) |
| L2 | VS | VS-CANCEL | 取消到退款 | [VS/VS-CANCEL.md](VS/VS-CANCEL.md) |
| L2 | EC | EC-EXAMPLE | 示例企业能力 | [EC/EC-EXAMPLE.md](EC/EC-EXAMPLE.md) |
| L2 | EC | EC-DELIVERY | 组织订单交付 | [EC-DELIVERY.md](EC/EC-DELIVERY.md) |
| L2 | EC | EC-SIGN | 回传包裹签收 | [EC-SIGN.md](EC/EC-SIGN.md) |
| L2 | EC | EC-PLATFORM | 传递交付通知 | [EC-PLATFORM.md](EC/EC-PLATFORM.md) |
| L1 | BD | BD-EXAMPLE | 示例业务域 | [BD-EXAMPLE/BD-EXAMPLE.md](BD/BD-EXAMPLE/BD-EXAMPLE.md) |
| L2 | BSD-L2 | BSD-EXAMPLE-L2 | 示例二级业务子域 | [BSD-EXAMPLE-L2.md](BD/BD-EXAMPLE/BSD-EXAMPLE-L2.md) |
| L3 | BSD-L3 | BSD-EXAMPLE-L3 | 示例三级业务子域 | [BSD-EXAMPLE-L3.md](BD/BD-EXAMPLE/BSD-EXAMPLE-L3.md) |
| L2 | BSD-L1 | BSD-EXAMPLE | 示例一级业务子域 | [BD-EXAMPLE/BSD-EXAMPLE.md](BD/BD-EXAMPLE/BSD-EXAMPLE.md) |
| L2 | BU | BU-EXAMPLE | 示例业务单元 | [BU-EXAMPLE.md](BU/BU-EXAMPLE.md) |
| L2 | BS | BS-EXAMPLE | 交易 | [BS-EXAMPLE.md](BS/BS-EXAMPLE.md) |
| L2 | BS | BS-FULFILLMENT | 履约 | [BS-FULFILLMENT.md](BS/BS-FULFILLMENT.md) |
| L2 | BS | BS-LOGISTICS | 物流 | [BS-LOGISTICS.md](BS/BS-LOGISTICS.md) |
| L2 | BS | BS-TECH | 技术服务 | [BS-TECH.md](BS/BS-TECH.md) |
| L2 | BI | BI-ORDER | 交易与履约共享的订单业务身份 | [BI-ORDER.md](BI/BI-ORDER.md) |
