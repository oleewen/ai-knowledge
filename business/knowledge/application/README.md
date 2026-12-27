---
type: Documentation
title: 应用架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 应用架构

[返回 · 业务知识库](../README.md)

**本层 SSOT**：无独立实体。解决方案资产保留为阶段材料，应用层实体不在本层定义。跨层不回写 SYS（由 SYS 单侧指向上层）。企业标准只引用企业 application。章节文件位于 `chapters/`。字段 [application-meta.md](../../../agent/modules/knowledge/instance/contracts/perspective-meta.md#应用视角)。

目录与阅读顺序见本页。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 方案概述 | [chapters/application-overview.md](chapters/application-overview.md) | 方案使命、用户场景、纳入范围、外部依赖。技术选用见技术视角 |
| 应用架构 | [chapters/application-architecture.md](chapters/application-architecture.md) | 方案上下文、职责边界、服务能力矩阵、演进路线。C4 画法见企业应用全景，分层禁则见企业参考架构 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
