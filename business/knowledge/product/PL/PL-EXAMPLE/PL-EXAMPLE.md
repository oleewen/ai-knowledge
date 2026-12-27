---
ontology:
  version: 1
  model_version: v2
  consumer_refs: ["PL-PLATFORM-EXAMPLE", "TC-MESSAGE"]
  id: "PL-EXAMPLE"
  type: "Product Line"
  title: "订单产品线"
  description: "为交易提供订单创建、取消和交付进度查询。"
  tags: ["product", "PL"]
  timestamp: "2026-10-06T00:00:00+08:00"
  hierarchy: "PL"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单产品线

## 关系

- parent: BS-EXAMPLE

## 跨视角

## 详细说明

本产品线支撑买家取消订单流程 BP-EXAMPLE。在系统库按所属产品线“订单产品线”反查“订单产品”，再沿产品的承接关系进入订单系统和订单应用。订阅 BS-TECH 的交付通知只用于更新进度，签收仍以履约核验的凭证为准。
