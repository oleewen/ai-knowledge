---
type: Documentation
title: 业务架构
---
# 业务架构

[返回 · 解决方案知识库](../README.md)

**本层 SSOT**：BSD-L2（`parent`→公司 L1，`mapped_by`→PD）。下层不建实体文件。跨层不回写 L3（由 L3.`parent` 单侧）。企业标准只引用公司 business。台账本页；字段 [business-meta.md](../../../agent/semantics/schema/perspective-meta.md#业务视角)。章节见 [chapters/index.md](chapters/index.md)。

目录与阅读顺序见 [index.md](index.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 业务概述 | [chapters/business-overview.md](chapters/business-overview.md) | 本方案背景与目标、方案范围。公司完整背景与商业模式只引用 |
| 业务域划分 | [chapters/business-domain-division.md](chapters/business-domain-division.md) | 二级子域与子域关系。L1 分类见公司层 business · business-domain-division |
| 价值链 | [chapters/business-value-chain.md](chapters/business-value-chain.md) | 本方案价值环节。公司环节全景与竞争壁垒只引用 |
| 组织角色 | [chapters/business-roles-and-organization.md](chapters/business-roles-and-organization.md) | 本方案业务角色。公司干系人与组织架构只引用 |
| 业务能力 | [chapters/business-capability.md](chapters/business-capability.md) | 本方案能力清单。公司能力框架与成熟度只引用 |
| 业务术语 | [chapters/business-glossary.md](chapters/business-glossary.md) | 概念模型、业务术语与术语映射 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | BSD | BSD-EXAMPLE-L2 | 示例二级子域 | [BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md](BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md) |
