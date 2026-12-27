---
type: Documentation
title: 业务架构
---
# 业务架构

[返回 · 业务知识库](../README.md)

**业务子域**由企业主定义，业务层只引用。企业标准只引用企业 business。台账本页；字段 [business-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#业务视角)。章节文件位于 `chapters/`。

`BU-EXAMPLE` 由企业层维护。业务层按 `BS-EXAMPLE` 组织流程与产品，业务单元不作为它们的父实体。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 业务概述 | [chapters/business-overview.md](chapters/business-overview.md) | 本方案背景与目标、方案范围。企业完整背景与商业模式只引用 |
| 业务域划分 | [chapters/business-domain-division.md](chapters/business-domain-division.md) | 引用二级子域与子域关系。各级主定义见企业层 business · business-domain-division |
| 价值链 | [chapters/business-value-chain.md](chapters/business-value-chain.md) | 本方案价值环节。企业环节全景与竞争壁垒只引用 |
| 组织角色 | [chapters/business-roles-and-organization.md](chapters/business-roles-and-organization.md) | 本方案业务角色。企业干系人与组织架构只引用 |
| 业务能力 | [chapters/business-capability.md](chapters/business-capability.md) | 本方案能力清单。企业能力与方案分配见企业层 business · enterprise-capability、business-solution |
| 业务术语 | [chapters/business-glossary.md](chapters/business-glossary.md) | 概念模型、业务术语与术语映射 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | BSD | BSD-EXAMPLE-L2 | 示例二级子域 | 企业主定义，本层仅引用 ID |
| L2 | BP | BP-EXAMPLE | 买家取消订单 | [BP-EXAMPLE.md](BP/BP-EXAMPLE/BP-EXAMPLE.md) |
