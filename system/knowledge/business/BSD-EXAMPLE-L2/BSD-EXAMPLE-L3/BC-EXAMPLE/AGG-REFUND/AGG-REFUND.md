---
ontology:
  version: 1
  id: "AGG-REFUND"
  type: "Aggregate"
  title: "示例退款申请"
  description: "退款申请以原请求号去重。"
  tags: ["business", "AGG"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "AGG"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例退款申请

## 关系

- implements_to: [BC-EXAMPLE](../BC-EXAMPLE.md)
- implemented_by: [AB-REFUND](AB-REFUND.md)

## 跨视角

- (none)

## 详细说明

退款申请以原请求号去重。申请受理与支付到账分别确认。
