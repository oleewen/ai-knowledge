---
type: Architecture Chapter
tags: [architecture, chapter]
title: 能力地图
---
# 能力地图

[返回 · 业务架构](../README.md)

本系统的三级子域、限界上下文、聚合与领域能力。

> **能力地图 SSOT**：企业级能力框架与成熟度见企业层 business · enterprise-capability。方案分配见企业层 business · business-solution。

## 三级子域

引用已核实的企业子域及其上级。未核实的历史编号单列。

## 限界上下文

写 BC 的编号、名称，各自对应的企业子域，`mapped_by` 哪个 PM。

## 聚合

写 AGG 的编号、名称，各 `implements_to` 哪个 BC。

## 领域能力

写 AB 的编号、名称，各 `implements_to` 哪个 AGG。
