---
type: Architecture Chapter
tags: [architecture, chapter]
title: 数据全景
---
<!-- markdownlint-disable-next-line MD025 -->
# 数据全景

[返回 · 数据架构](../README.md)

## 架构全景

沿 BO 查唯一主要 DD，再按 ENT 核对逻辑存储 DS 与属性来源。一个 DS 可以承载多个 DD 的数据，同库不推定同域。人工凭据按原件和保管责任核实，无须补造数字化映射。

按[交接时间示例](data-standards.md#标准覆盖范围)，交易订单经订单号关联履约单，履约单经履约单号关联两个包裹。即使三份查询投影共用一个存储，确认、出库、签收仍分别回查交易、履约、物流的主定义。
