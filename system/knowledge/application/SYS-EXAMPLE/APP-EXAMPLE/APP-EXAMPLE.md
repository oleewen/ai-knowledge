---
ontology:
  version: 1
  id: "APP-EXAMPLE"
  type: "Application"
  title: "订单应用"
  description: "执行订单创建、取消并展示交付进度。"
  tags: ["application", "APP"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "APP"
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单应用

## 关系

- implements_to: [SYS-EXAMPLE](../SYS-EXAMPLE.md)
- implemented_by: [APP-EXAMPLE/MS-EXAMPLE](MS-EXAMPLE/MS-EXAMPLE.md)
- supports_to: [BC-EXAMPLE](../../../business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md)

## 跨视角

- uses_to:
  - [DS-EXAMPLE](../../../data/DD-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md)

## 详细说明

订单应用沿[订单微服务](MS-EXAMPLE/MS-EXAMPLE.md)查创建与取消能力。在应用库按微服务和应用能力反查承担操作，再沿操作的入口关系分别查“示例 API：创建”和“买家取消订单入口”。履约回传交付进度，订单应用不替物流方出具凭证。

**交付进度走查（虚构）**

订单 O3 有两个包裹。BS-LOGISTICS 逐件回传，BS-FULFILLMENT 查证后向交易交接。下列输入仅含已核实的签收凭证。订单应用展示时按订单号和预期包裹号复核。第一次收到 P1 仍待 P2，第二次收到 P1 进度不变。补齐 P2 后才显示整单签收。BS-TECH 的通知投递回执不能代替签收凭证。

```yaml
event:
  id: 整单签收
  producer: BS-FULFILLMENT
  consumers: [BS-EXAMPLE]
  order: O3
  expected: [P1, P2]
  aggregation_rule: all
receipts:
  - {order: O3, parcel_id: P1, evidence: L1}
  - {order: O3, parcel_id: P1, evidence: L1}
  - {order: O3, parcel_id: P2, evidence: L2}
```
