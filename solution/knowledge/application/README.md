---
type: Documentation
title: 应用架构
---
# 应用架构

[返回 · 解决方案知识库](../README.md)

**本层 SSOT**：SLN（一仓一 SLN）。下层不建实体文件。跨层不回写 SYS（由 SYS 单侧指向上层）。企业标准只引用公司 application。章节见 [chapters/index.md](chapters/index.md)。字段 [application-meta.md](../../../agent/semantics/schema/perspective-meta.md#应用视角)。

目录与阅读顺序见 [index.md](index.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 方案概述 | [chapters/application-overview.md](chapters/application-overview.md) | 方案使命、用户场景、纳入范围、外部依赖。技术选用见技术视角 |
| 应用架构 | [chapters/application-architecture.md](chapters/application-architecture.md) | 方案上下文、职责边界、服务能力矩阵、演进路线。C4 画法与分层禁则见公司层 application · application-architecture |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | SLN | SLN-EXAMPLE | 示例解决方案 | [SLN-EXAMPLE.md](SLN-EXAMPLE.md) |
