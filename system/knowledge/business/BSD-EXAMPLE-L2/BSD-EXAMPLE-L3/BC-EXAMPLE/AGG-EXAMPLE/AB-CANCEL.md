---
ontology:
  version: 1
  model_version: v2
  id: "AB-CANCEL"
  type: "Aggregate Behavior"
  title: "取消订单"
  description: "同时提交订单状态与取消记录。"
  tags: ["business", "AB"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AB"
---
<!-- markdownlint-disable-next-line MD025 -->
# 取消订单

## 关系

- implements_to: [AGG-EXAMPLE](AGG-EXAMPLE.md)

## 跨视角

- mapped_by: [UC-CANCEL](../../../../../product/UC/UC-CANCEL/UC-CANCEL.md)

## 详细说明

满足 SR-CANCEL 时，按订单号原子写入取消前支付状态、取消记录和已取消状态。失败全部回滚，不触发后续操作。重复请求不再改变状态，已取消不得再次支付。
