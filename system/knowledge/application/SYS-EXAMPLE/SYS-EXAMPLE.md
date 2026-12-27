---
ontology:
  version: 1
  model_version: v2
  id: "SYS-EXAMPLE"
  type: "System"
  title: "订单系统"
  description: "订单系统唯一承接订单产品。"
  tags: ["application", "SYS"]
  timestamp: "2026-09-13T00:00:00+08:00"
  hierarchy: "SYS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单系统

## 关系

- implements_to: [PD-EXAMPLE](../../product/PD/PD-EXAMPLE/PD-EXAMPLE.md)
- implemented_by: [APP-EXAMPLE](APP-EXAMPLE/APP-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

- 订单系统唯一承接订单产品，由[订单应用](APP-EXAMPLE/APP-EXAMPLE.md)处理创建、[取消](../SC/SC-CANCEL/SC-CANCEL.md)和交付进度查询。
- 订单创建样例引用企业应用架构原则（architecture-principles）`AA-01`，适用应用与例外依据见[订单创建的适用范围](../chapters/application-architecture.md#订单创建的适用范围)。
