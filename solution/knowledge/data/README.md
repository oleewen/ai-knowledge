---
type: Documentation
title: 数据架构
---
# 数据架构

[返回 · 解决方案知识库](../README.md)

**本层 SSOT**：MDG（一 SLN 可多条）。下层不建实体文件。跨层不回写 DS（由 DS.`implements_to` 单侧）。企业标准只引用公司 data。章节见 [chapters/index.md](chapters/index.md)。字段 [data-meta.md](../../../agent/semantics/schema/perspective-meta.md#数据视角)。

目录与阅读顺序见 [index.md](index.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 数据概述 | [chapters/data-overview.md](chapters/data-overview.md) | 本方案数据主权与跨系统交接。企业原则、全景、生命周期见公司层 data · data-overview；仓湖、治理、安全见公司层对应章 |
| 数据模型 | [chapters/data-model.md](chapters/data-model.md) | 主数据逻辑模型与黄金记录 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | MDG | MDG-EXAMPLE | 示例主数据域 | [MDG-EXAMPLE.md](MDG-EXAMPLE.md) |
