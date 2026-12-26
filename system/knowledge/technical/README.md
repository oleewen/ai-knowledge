---
type: Documentation
title: 技术架构
---
# 技术架构

[返回 · 系统知识库](../README.md)

**本层 SSOT**：无独立技术服务或技术平台实体；系统引用企业层 TC 与技术服务型 PL。企业标准只引用企业 technical。方案 SSOT 只引用业务 technical。字段 [technical-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#技术视角)。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 技术概述 | [chapters/technical-overview.md](chapters/technical-overview.md) | 本系统技术选用与例外。企业 TC 与 PL 只引用 |
| 云基础设施 | [chapters/technical-infrastructure.md](chapters/technical-infrastructure.md) | 本系统基础设施选用与例外。方案/企业基建只引用 |
| 可观测性 | [chapters/technical-observability.md](chapters/technical-observability.md) | 本系统可观测性选用与例外。方案/企业可观测性只引用 |
| 中间件 | [chapters/technical-middleware.md](chapters/technical-middleware.md) | 本系统选用哪些中间件，对应 MW/CMP |
| 性能扩展 | [chapters/technical-performance-scalability.md](chapters/technical-performance-scalability.md) | 性能基线、容量、扩展与性能测试 |
| 高可用与容灾 | [chapters/technical-ha-and-dr.md](chapters/technical-ha-and-dr.md) | 高可用、容灾、熔断降级与混沌工程 |

## 实体

本层不落实体文件；技术服务引用 PL，技术能力引用企业 TC。
