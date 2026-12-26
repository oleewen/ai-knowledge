---
ontology:
  version: 1
  id: "BC-EXAMPLE"
  type: "Bounded Context"
  title: "示例限界上下文"
  description: "限界上下文。"
  tags: ["business", "BC"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "BC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例限界上下文

## 关系

- implemented_by: [AGG-EXAMPLE](AGG-EXAMPLE/AGG-EXAMPLE.md)
- implemented_by: [AGG-REFUND](AGG-REFUND/AGG-REFUND.md)
- supported_by: [APP-EXAMPLE](../../../../application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md)

## 跨视角

- mapped_by: [APP-EXAMPLE/MS-EXAMPLE](../../../../application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)
- mapped_by: [PM-EXAMPLE](../../../../product/PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md)

## 详细说明

- 限界上下文。原三级子域的企业映射待核实。
