---
type: Documentation
title: 产品架构
---
# 产品架构

[返回 · 业务知识库](../README.md)

**本层 SSOT**：PD、BP；ST 内嵌 BP，ACT 在业务层首次定义。下层不建实体文件。跨层回写不登记（PM 等由系统侧 `implements_to` 单侧指向上层）；`PD.uses_to` SYS 除外。企业标准只引用企业 product。章节文件位于 `chapters/`。字段 [product-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#产品视角)。

目录与阅读顺序见本页。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 产品概述 | [chapters/product-overview.md](chapters/product-overview.md) | 本方案的 BS、PD 与 BP。企业定位与路线只引用 |
| 产品线 | [chapters/product-line.md](chapters/product-line.md) | 本方案 BS 的 PD 定位、职责与组合；外部方案协作单列 |
| 产品架构 | [chapters/product-architecture.md](chapters/product-architecture.md) | 产品服务、业务流程与内嵌步骤。PM 以下不在本层 |
| 度量标准 | [chapters/product-metrics.md](chapters/product-metrics.md) | 本方案北极星与核心指标。企业埋点、A/B、行为分析只引用 |
| 体验设计 | [chapters/product-ux.md](chapters/product-ux.md) | 本方案交互流程与产品原型。企业设计规范与无障碍只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | PD | PD-EXAMPLE | 示例产品 | [BU-EXAMPLE/PD-EXAMPLE/PD-EXAMPLE.md](BU-EXAMPLE/PD-EXAMPLE/PD-EXAMPLE.md) |
| L2 | PD | PD-PLATFORM-EXAMPLE | 示例技术服务型产品 | [BU-EXAMPLE/PD-PLATFORM-EXAMPLE/PD-PLATFORM-EXAMPLE.md](BU-EXAMPLE/PD-PLATFORM-EXAMPLE/PD-PLATFORM-EXAMPLE.md) |
