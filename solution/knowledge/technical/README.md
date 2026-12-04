---
type: Documentation
title: 技术架构
---
# 技术架构

[返回 · 解决方案知识库](../README.md)

**本层 SSOT**：TS（`implements_to` 公司 TPL）。下层不建实体文件。跨层不回写 MW（由 MW.`implements_to` 单侧）。企业标准只引用公司 technical。章节见 [chapters/index.md](chapters/index.md)。字段 [technical-meta.md](../../../agent/semantics/schema/perspective-meta.md#技术视角)。

目录与阅读顺序见 [index.md](index.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 技术概述 | [chapters/technical-overview.md](chapters/technical-overview.md) | 本方案的技术选用与例外。公司选型、DevOps、安全、开发环境只引用 |
| 云基础设施 | [chapters/technical-infrastructure.md](chapters/technical-infrastructure.md) | 本方案的基础设施选用与例外。公司部署、网络、云资源、容器、流量只引用 |
| 可观测性 | [chapters/technical-observability.md](chapters/technical-observability.md) | 本方案的可观测性选用与例外。公司指标、日志、链路、告警只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | TS | TS-EXAMPLE | 示例技术服务 | [TS-EXAMPLE.md](TS/TS-EXAMPLE.md) |
