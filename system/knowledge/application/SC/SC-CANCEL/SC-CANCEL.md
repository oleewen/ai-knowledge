---
ontology:
  version: 1
  model_version: v2
  id: "SC-CANCEL"
  type: "System Capability"
  title: "订单取消能力"
  description: "为买家核实取消及后续交接结果。"
  tags: ["application", "SC"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "SC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单取消能力

## 关系

- implemented_by: [FT-CANCEL](../../../product/FT/FT-CANCEL/FT-CANCEL.md)
- implemented_by: [AC-CANCEL](../../APP-EXAMPLE/MS-EXAMPLE/AC-CANCEL.md)
- implemented_by: [AC-RELEASE](../../APP-EXAMPLE/MS-EXAMPLE/AC-RELEASE.md)

## 跨视角

- (none)

## 详细说明

仅归属 SYS-EXAMPLE。[订单应用](../../SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md)按订单号汇合 C01 的取消记录、C02 的库存回执和 C03 适用的退款凭据。缺任一必要回执均待核实，退款受理与到账分列。
