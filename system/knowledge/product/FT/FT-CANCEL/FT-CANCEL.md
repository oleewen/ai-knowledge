---
ontology:
  version: 1
  model_version: v2
  id: "FT-CANCEL"
  type: "Feature"
  title: "订单取消"
  description: "买家申请取消本人未发货的订单。"
  tags: ["product", "FT"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "FT"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单取消

## 关系

- parent: [PM-EXAMPLE](../../PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md)
- children: [UC-CANCEL](../../UC/UC-CANCEL/UC-CANCEL.md)
- implements_to: [SC-CANCEL](../../../application/SC/SC-CANCEL/SC-CANCEL.md)

## 跨视角

- (none)

## 详细说明

R1 · 核对本人和订单状态。R2 · 取消提交后释放库存，原订单已支付时申请退款。
