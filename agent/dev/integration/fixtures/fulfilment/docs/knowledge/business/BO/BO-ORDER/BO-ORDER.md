---
ontology:
  version: 1
  model_version: v2
  id: "BO-ORDER"
  type: "Business Object"
  title: "履约订单"
  description: "履约方按订单号核对客户类型。"
  tags: ["business", "BO"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "BO"
  main_definition_bs: "BS-FULFILLMENT"
  identity_contract: "BI-ORDER"
  dimensions: '[{"id":"customer","required":true,"lookup":["BO-ORDER","customer_type"],"value_sources":["explicit","handoff_context","business_object_lookup"]}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 履约订单

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

隔离样例。BS-FULFILLMENT 接单时收紧客户类型，按订单查 customer_type。同名字段不能替代约定来源。仓库类型由履约系统另行核实。

以下为履约向交易回传签收的隔离交接样例，未核实生产协议。

```yaml
id: 签收进度交接
maintainer: BS-FULFILLMENT
sides: [BS-FULFILLMENT, BS-EXAMPLE]
trigger_event: 整单签收
objects: [BO-ORDER]
identity_mapping: BI-ORDER 按区域与已知客户类型交接，按订单号查对象
preconditions: 物流签收凭证与订单的预期包裹逐件匹配
acceptance: 交易方按订单号核对齐套后记录进度并回执
deadline: 展示整单签收前
failure_handling: 缺件由履约追查物流凭证，交易保持待核实
responsibility_transfer: 履约负责核实签收，交易确认接收后负责展示
```
