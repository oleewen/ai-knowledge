---
type: Documentation
title: 产品架构
---
# 产品架构

[返回 · 业务知识库](../README.md)

**本层 SSOT**：PL。BP、ACT 由[业务视角](../business/README.md)维护，ST 内嵌于 BP。跨层回写不登记（PD 由系统侧 `parent` 单侧指向 PL）。按企业产品分类章在 PL 填写适用的 `product_classes`，规划 PL 附 `plan_ref`。跨方案复用只引用原 PL。度量和体验沿用企业标准。章节文件位于 `chapters/`。字段 [product-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#产品视角)。

目录与阅读顺序见本页。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 产品概述 | [chapters/product-overview.md](chapters/product-overview.md) | 本方案的 BS、PL 与 BP。企业定位与路线只引用 |
| 产品线 | [chapters/product-line.md](chapters/product-line.md) | 本方案 BS 的 PL 定位、职责与组合；外部方案协作单列 |
| 产品架构 | [chapters/product-architecture.md](chapters/product-architecture.md) | 产品服务、业务流程与内嵌步骤。PM 以下不在本层 |
| 度量标准 | [chapters/product-metrics.md](chapters/product-metrics.md) | 本方案北极星与核心指标。企业埋点、A/B、行为分析只引用 |
| 体验设计 | [chapters/product-ux.md](chapters/product-ux.md) | 本方案交互流程与产品原型。企业设计规范与无障碍只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | PL | PL-EXAMPLE | 示例产品线 | [PL/PL-EXAMPLE/PL-EXAMPLE.md](PL/PL-EXAMPLE/PL-EXAMPLE.md) |
| L2 | PL | PL-PLATFORM-EXAMPLE | 示例技术服务型产品线 | [PL/PL-PLATFORM-EXAMPLE/PL-PLATFORM-EXAMPLE.md](PL/PL-PLATFORM-EXAMPLE/PL-PLATFORM-EXAMPLE.md) |
