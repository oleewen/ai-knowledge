---
type: Architecture Chapter
tags: [architecture, chapter]
title: 组织与职责
---
<!-- markdownlint-disable-next-line MD025 -->
# 组织与职责

[返回 · 业务架构](../README.md)

## 干系人地图

买家关注每件商品能否交到手中。交易中心负责[整体结果](../VC/VC-EXAMPLE.md)，履约组负责[购买到收货](../VS/VS-PURCHASE.md)的端到端结果。

## 业务角色

订单专员确认购买，仓库专员接单，配送员交付包裹。仓配组对交付阶段负责，按[能力分配](business-solution.md)向配送组核对签收记录。

## 组织架构

[零售业务单元](../BU/BU-EXAMPLE.md)参与交易和履约。各方案单独登记唯一主责组织，未建模 BU 时也须核实主责。参与单位、阶段负责人和方案主责组织分别核对。
