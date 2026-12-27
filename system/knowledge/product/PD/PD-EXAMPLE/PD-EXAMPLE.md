---
ontology:
  version: 1
  model_version: v2
  id: "PD-EXAMPLE"
  type: "Product"
  title: "订单产品"
  description: "由订单系统承接交易订单。"
  tags: ["product", "PD"]
  timestamp: "2026-12-25T00:00:00+08:00"
  hierarchy: "PD"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单产品

## 关系

- parent: PL-EXAMPLE
- children: [PM-EXAMPLE](../../PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md)
- children: [SR-EXAMPLE](../../SR/SR-EXAMPLE/SR-EXAMPLE.md)
- children: [SR-CANCEL](../../SR/SR-CANCEL/SR-CANCEL.md)
- implemented_by: [SYS-EXAMPLE](../../../application/SYS-EXAMPLE/SYS-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

本产品由[订单系统](../../../application/SYS-EXAMPLE/SYS-EXAMPLE.md)独立承接。
