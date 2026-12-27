---
type: Documentation
title: 数据架构
---
# 数据架构

[返回 · 系统知识库](../README.md)

**本层 SSOT**：DD / DS / ENT。数据域 DD 由系统层主定义，DS/ENT 在系统层首次定义。下层不建实体文件。跨层回写不登记。企业标准只引用企业 data。方案 SSOT 只引用业务 data。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 数据概述 | [chapters/data-overview.md](chapters/data-overview.md) | 本系统数据范围与跨服务交接。方案主权与交接只引用，企业标准见 data-standards，共享见 data-sharing |
| 数据模型 | [chapters/data-model.md](chapters/data-model.md) | 数据源与数据实体。主数据见方案。下层不建实体文件。跨层回写不登记。 |
| 数据存储 | [chapters/data-storage.md](chapters/data-storage.md) | 存储类型与数据分片 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L1 | DD | DD-EXAMPLE | 示例数据域 | [DD/DD-EXAMPLE/DD-EXAMPLE.md](DD/DD-EXAMPLE/DD-EXAMPLE.md) |
| L2 | DS | DS-EXAMPLE | 示例数据源 | [DD-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md](DD-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md) |
| L3 | ENT | ENT-EXAMPLE | 示例实体 | [DD-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md](DD-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md) |
