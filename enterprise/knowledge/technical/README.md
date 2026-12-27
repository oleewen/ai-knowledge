---
type: Documentation
title: 技术架构
---
# 技术架构

[返回 · 企业知识库](../README.md)

企业维护技术能力和准入政策。技术服务型 PL 由所属业务方案维护。见[实体](#实体)和[技术视角字段](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#技术视角)。

[旧章节归档对照](chapter-mapping.md)保留开发环境、选型等原有小节的去向。方案与系统保留各自的落地章节。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 技术架构原则 | [chapters/technology-principles.md](chapters/technology-principles.md) | 按交付要求选型，分开核实供给和运行 |
| 技术能力全景 | [chapters/technology-capability.md](chapters/technology-capability.md) | 从消息服务查订阅能力及供需双方 |
| 技术治理 | [chapters/technology-governance.md](chapters/technology-governance.md) | 准入、推荐、淘汰和例外审批 |
| 基础设施 | [chapters/infrastructure.md](chapters/infrastructure.md) | 部署、网络、容器与流量 |
| 研发工程 | [chapters/engineering-and-devops.md](chapters/engineering-and-devops.md) | 开发环境、流水线与发布 |
| 技术安全 | [chapters/security.md](chapters/security.md) | 身份、加密、审计与合规 |
| 可观测性 | [chapters/observability.md](chapters/observability.md) | 指标、日志、链路与告警 |
| 高可用与容灾 | [chapters/availability-and-disaster-recovery.md](chapters/availability-and-disaster-recovery.md) | 故障隔离、恢复与演练 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | TC | TC-EXAMPLE | 主库数据库连接 | [TC/TC-EXAMPLE.md](TC/TC-EXAMPLE.md) |
| L1 | TC | TC-MESSAGE | 消息服务 | [TC/TC-MESSAGE.md](TC/TC-MESSAGE.md) |
| L1 | TC | TC-SUBSCRIBE | 消息订阅 | [TC/TC-SUBSCRIBE.md](TC/TC-SUBSCRIBE.md) |
