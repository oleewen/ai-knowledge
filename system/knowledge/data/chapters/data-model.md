---
type: Architecture Chapter
tags: [architecture, chapter]
title: 数据模型
---
# 数据模型

[返回 · 数据架构](../README.md)

本系统的数据源与数据实体。

> **数据模型 SSOT**：主数据逻辑模型与黄金记录见业务层 data · data-model。原则与生命周期见企业层 data · data-principles，全景见 data-landscape。

## 数据源

写 DS 的编号、名称，经 ENT 对应哪些 DD，`used_by` 哪个 APP。存储类型不写在这里。

## 数据实体

写 ENT 的编号、名称，各 `implements_to` 哪个 DS，`maps_to` 哪个 AGG。
