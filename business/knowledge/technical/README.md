---
type: Documentation
title: 技术架构
---
# 技术架构

[返回 · 业务知识库](../README.md)

**供给边界**：技术服务型 PL 及内嵌服务目录由 BS-TECH 维护，交易只消费；TC 仅企业层定义，下层不建实体文件。跨层不回写 MW（由 MW.`implements_to` 单侧）。企业标准只引用企业 technical。章节文件位于 `chapters/`。字段 [technical-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#技术视角)。

[交易产品线](../product/PL/PL-EXAMPLE/PL-EXAMPLE.md) 消费 PL-PLATFORM-EXAMPLE#subscribe。供给来源为 BS-TECH 隔离样例 v2，仅覆盖交付通知。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 技术概述 | [chapters/technical-overview.md](chapters/technical-overview.md) | 本方案的技术服务与例外。企业技术治理、研发工程与技术安全只引用 |
| 云基础设施 | [chapters/technical-infrastructure.md](chapters/technical-infrastructure.md) | 本方案的基础设施选用与例外。企业部署、网络、云资源、容器、流量只引用 |
| 可观测性 | [chapters/technical-observability.md](chapters/technical-observability.md) | 本方案的可观测性选用与例外。企业指标、日志、链路、告警只引用 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
