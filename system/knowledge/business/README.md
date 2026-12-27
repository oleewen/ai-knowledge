---
type: Documentation
title: 业务架构
---
# 业务架构

[返回 · 系统知识库](../README.md)

**本层 SSOT**：BC→AGG→AB。各级 BSD 由企业维护。企业标准只引用企业 business。方案 SSOT 只引用业务 business。

旧标识 `BSD-EXAMPLE-L3` 的父域是 `BSD-EXAMPLE-L2`。企业主定义及 BC 映射待核实，禁止将二者合并或把系统目录登记为子域。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 业务概述 | [chapters/business-overview.md](chapters/business-overview.md) | 本系统背景与目标、业务范围。企业/方案完整背景与二级子域只引用 |
| 价值链 | [chapters/business-value-chain.md](chapters/business-value-chain.md) | 本系统价值环节。企业/方案环节全景只引用 |
| 组织角色 | [chapters/business-roles-and-organization.md](chapters/business-roles-and-organization.md) | 本系统业务角色。企业组织与方案角色只引用 |
| 业务术语 | [chapters/business-glossary.md](chapters/business-glossary.md) | 概念模型、业务术语与术语映射 |
| 能力地图 | [chapters/business-capability-map.md](chapters/business-capability-map.md) | 三级子域、限界上下文、聚合与领域能力。企业能力成熟度只引用 |
| 业务流程 | [chapters/business-processes.md](chapters/business-processes.md) | 流程组、主链与分支流程 |
| 规则策略 | [chapters/business-rules-and-policies.md](chapters/business-rules-and-policies.md) | 业务规则清单、合规与风控、策略与决策 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L5 | BC | BC-EXAMPLE | 示例限界上下文 | [BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md) |
| L6 | AGG | AGG-EXAMPLE | 示例聚合 | [BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md) |
| L7 | AB | AB-EXAMPLE | 示例能力 | [BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md) |
| L7 | AB | AB-CANCEL | 取消订单 | [AB-CANCEL.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-CANCEL.md) |
| L7 | AB | AB-REFUND | 示例退款受理 | [BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-REFUND/AB-REFUND.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-REFUND/AB-REFUND.md) |
| L6 | AGG | AGG-REFUND | 示例退款申请 | [BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-REFUND/AGG-REFUND.md](BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-REFUND/AGG-REFUND.md) |
