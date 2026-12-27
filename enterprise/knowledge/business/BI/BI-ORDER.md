---
ontology:
  version: 1
  model_version: v2
  id: "BI-ORDER"
  type: "Business Identity"
  title: "交易与履约共享的订单业务身份"
  description: "按配送区域和可选的客户类型识别订单适用的业务条件。"
  tags: ["business", "BI"]
  timestamp: "2026-12-27T13:40:00+08:00"
  hierarchy: "BI"
  dimensions: '[{"id":"region","semantics":"配送区域","required":true,"value_sources":["explicit","handoff_context"]},{"id":"customer","semantics":"客户类型","required":false,"value_sources":["explicit","handoff_context","business_object_lookup"]}]'
  dimension_mapping: '{"BI-ORDER":{"region":"region","customer":"customer"}}'
---
<!-- markdownlint-disable-next-line MD025 -->
# 交易与履约共享的订单业务身份

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

交易方须提供配送区域，已知客户类型时一并传递。接收方按映射读取共享维度，收紧要求时自行声明补齐来源和组合约束。

在同一目标契约下，各维度值相同即等价。订单号用于查询订单，不参与业务身份判等。
