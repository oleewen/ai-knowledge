---
ontology:
  version: 1
  model_version: v2
  id: "UC-CANCEL"
  type: "Use Case"
  title: "买家取消订单"
  description: "核对取消记录、库存释放和按需退款。"
  tags: ["product", "UC"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "UC"
  sc_ref: "SC-CANCEL"
---
<!-- markdownlint-disable-next-line MD025 -->
# 买家取消订单

## 关系

- parent: [FT-CANCEL](../../FT/FT-CANCEL/FT-CANCEL.md)

## 跨视角

- maps_to: [AB-CANCEL](../../../business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-CANCEL.md)
- uses_to: [AC-CANCEL](../../../application/APP-EXAMPLE/MS-EXAMPLE/AC-CANCEL.md)
- uses_to: [AC-RELEASE](../../../application/APP-EXAMPLE/MS-EXAMPLE/AC-RELEASE.md)

## 详细说明

买家选择本人未发货订单，提交订单号。按 SR-CANCEL 拒绝越权和已发货请求。受理后凭取消记录查库存释放，已支付另查原退款请求号。缺必要凭据时显示待核实。
