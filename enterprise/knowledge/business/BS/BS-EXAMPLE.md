---
ontology:
  version: 1
  model_version: v2
  id: "BS-EXAMPLE"
  type: "Business Solution"
  title: "交易"
  description: "确认购买和取消时核实订单状态，向买家展示交付进度。"
  tags: ["business", "BS"]
  timestamp: "2026-12-27T14:08:00+08:00"
  hierarchy: "BS"
  responsibility_org: "交易中心"
  service_scope: "确认购买和取消时核实订单状态，向买家展示交付进度。"
  effective_standard: "示例订单交接标准（按订单号核对交接结果）"
  ec_assignments: '[{"ec":"EC-EXAMPLE","role":"主责","organization":"订单组","scope":"订单服务","service_users":"买家","requirement":"确认订单状态后再交接"},{"ec":"EC-DELIVERY","role":"使用","organization":"订单组","scope":"订单服务","service_users":"买家","requirement":"展示交付进度"}]'
  applies_to_bu: ["BU-EXAMPLE"]
---
<!-- markdownlint-disable-next-line MD025 -->
# 交易

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

确认购买和取消时核实订单状态，向买家展示交付进度。在交易业务库按归属方案“交易”反查业务流程和产品线，分别打开“买家取消订单”和“订单产品线”。履约方 BS-FULFILLMENT 核对物流方 BS-LOGISTICS 的签收凭证。公共通知平台由 BS-TECH 提供，交易仅订阅通知。
