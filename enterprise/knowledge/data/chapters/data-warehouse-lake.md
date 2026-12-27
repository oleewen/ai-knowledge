---
type: Architecture Chapter
tags: [architecture, chapter]
title: 数据仓库与数据湖
---
<!-- markdownlint-disable-next-line MD025 -->
# 数据仓库与数据湖

[返回 · 数据架构](../README.md)

**结论**：企业级数仓分层与湖仓一体标准。

## 数仓分层

ODS/DWD/DWS/ADS 职责与刷新频率。

## 维度建模

按粒度对齐维度与度量。包裹签收按包裹号去重，整单签收按订单号核对齐套条件。保留来源键和刷新时间，分析副本沿[共享记录](data-sharing.md#跨域交接)回查权威来源。

## 数据湖

湖格式、catalog、分区与湖仓关系。

## 数据集市

主题集市范围、刷新与防重复建设。
