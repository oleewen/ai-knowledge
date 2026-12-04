---
type: Documentation
title: 产品架构
---
# 产品架构

[返回 · 解决方案知识库](../README.md)

**本层 SSOT**：PL、PD、BP、BSP。下层不建实体文件。跨层回写不登记（PM 等由系统侧 `implements_to` 单侧指向上层）；`PD.uses_to` SYS 除外。企业标准只引用公司 product。章节见 [chapters/index.md](chapters/index.md)。字段 [product-meta.md](../../../agent/semantics/schema/perspective-meta.md#产品视角)。

目录与阅读顺序见 [index.md](index.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 产品概述 | [chapters/product-overview.md](chapters/product-overview.md) | 本方案唯一 PL、一条 BP、多个 PD 及相关 BSP。公司定位与路线只引用 |
| 产品线 | [chapters/product-line.md](chapters/product-line.md) | 本方案 PL 定位、职责与 PD 组合；外部方案协作单列 |
| 产品架构 | [chapters/product-architecture.md](chapters/product-architecture.md) | 产品服务、业务流程与业务子流程。PM 以下不在本层 |
| 度量标准 | [chapters/product-metrics.md](chapters/product-metrics.md) | 本方案北极星与核心指标。公司埋点、A/B、行为分析只引用 |
| 体验设计 | [chapters/product-ux.md](chapters/product-ux.md) | 本方案交互流程与产品原型。公司设计规范与无障碍只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | PL | PL-EXAMPLE | 示例产品线 | [PL-EXAMPLE/PL-EXAMPLE.md](PL-EXAMPLE/PL-EXAMPLE.md) |
| L2 | PD | PD-EXAMPLE | 示例产品服务 | [PL-EXAMPLE/PD-EXAMPLE.md](PL-EXAMPLE/PD-EXAMPLE.md) |
| L1 | BP | BP-EXAMPLE | 示例业务流程 | [BP/BP-EXAMPLE.md](BP/BP-EXAMPLE.md) |
| L2 | BSP | BSP-EXAMPLE | 示例业务子流程 | [BP/BSP-EXAMPLE.md](BP/BSP-EXAMPLE.md) |
