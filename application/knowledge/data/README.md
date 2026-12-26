---
type: Documentation
title: 数据架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 数据架构

[返回 · 应用知识库](../README.md)

应用侧数据入口：TBL / PDS SSOT；DD/DS/ENT 由系统层首次定义。实体台账见下方「实体」表。上游实体引用遵循[上游引用说明](../README.md#上游引用)。归档目标章 ∈ `chapters/`。存储类型与分片在系统层 data · 数据存储。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 数据模型 | [chapters/data-model.md](chapters/data-model.md) | 物理表与模型版本 |

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L4 | TBL | TBL-EXAMPLE | 示例数据表 | [ENT-EXAMPLE/TBL-EXAMPLE.md](ENT-EXAMPLE/TBL-EXAMPLE.md) |
| L4 | TBL | TBL-DETAIL | 示例扩展表 | [ENT-EXAMPLE/TBL-DETAIL.md](ENT-EXAMPLE/TBL-DETAIL.md) |
| L4 | TBL | TBL-REPLAY | 示例重放进度表 | [ENT-EXAMPLE/TBL-REPLAY.md](ENT-EXAMPLE/TBL-REPLAY.md) |
| L4 | PDS | PDS-SNAPSHOT | 示例查询快照 | [ENT-EXAMPLE/PDS-SNAPSHOT.md](ENT-EXAMPLE/PDS-SNAPSHOT.md) |
