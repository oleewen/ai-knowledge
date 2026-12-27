---
type: Documentation
title: 产品架构
---
# 产品架构

[返回 · 系统知识库](../README.md)

**本层 SSOT**：PD→可选 PM→FT→UC，SR 属于 PD。PL、BP、业务方案由上游维护。本模板未登记父库，使用纯 ID。企业标准只引用企业 product。产品线见业务层产品视角，业务流程见业务层业务视角。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 产品概述 | [chapters/product-overview.md](chapters/product-overview.md) | 本系统纳入的 PM。企业定位与方案产品线/服务/流程只引用 |
| 产品架构 | [chapters/product-architecture.md](chapters/product-architecture.md) | 产品模块 |
| 信息架构 | [chapters/product-information-architecture.md](chapters/product-information-architecture.md) | 导航与页面层级。设计规范与页面原型见企业层 product · product-experience |
| 产品功能 | [chapters/product-feature.md](chapters/product-feature.md) | 功能点与功能需求 |
| 用户旅程与场景 | [chapters/product-user-journeys.md](chapters/product-user-journeys.md) | 旅程、用例与业务规则 |
| 度量标准 | [chapters/product-metrics.md](chapters/product-metrics.md) | 本系统北极星与核心指标。企业埋点/A/B 与方案指标只引用 |
| 体验设计 | [chapters/product-ux.md](chapters/product-ux.md) | 本系统交互流程与产品原型。企业规范与方案体验只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | PD | PD-EXAMPLE | 订单产品 | [PD/PD-EXAMPLE/PD-EXAMPLE.md](PD/PD-EXAMPLE/PD-EXAMPLE.md) |
| L3 | PM | PM-EXAMPLE | 示例产品模块 | [PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md](PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md) |
| L4 | FT | FT-EXAMPLE | 示例功能 | [FT/FT-EXAMPLE/FT-EXAMPLE.md](FT/FT-EXAMPLE/FT-EXAMPLE.md) |
| L4 | FT | FT-CANCEL | 订单取消 | [FT-CANCEL.md](FT/FT-CANCEL/FT-CANCEL.md) |
| L5 | UC | UC-EXAMPLE | 示例用例 | [UC/UC-EXAMPLE/UC-EXAMPLE.md](UC/UC-EXAMPLE/UC-EXAMPLE.md) |
| L5 | UC | UC-CANCEL | 买家取消订单 | [UC-CANCEL.md](UC/UC-CANCEL/UC-CANCEL.md) |
| L7 | SR | SR-EXAMPLE | 示例系统规则 | [SR/SR-EXAMPLE/SR-EXAMPLE.md](SR/SR-EXAMPLE/SR-EXAMPLE.md) |
| L7 | SR | SR-CANCEL | 订单取消条件 | [SR-CANCEL.md](SR/SR-CANCEL/SR-CANCEL.md) |
