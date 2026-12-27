---
ontology:
  version: 1
  model_version: v2
  id: "VS-PURCHASE"
  type: "Value Stream"
  title: "购买到收货"
  description: "履约组负责从买家提交订单到买家签收的端到端交付。"
  tags: ["business", "VS"]
  timestamp: "2026-12-27T13:40:00+08:00"
  hierarchy: "VS"
  trigger: "买家提交订单"
  target: "买家"
  outcome: "买家签收"
  end_to_end_owner: "履约组"
  stages: '[{"id":"confirm","participants":["买家","订单专员"],"stage_owner":"订单组","inputs":["购买请求"],"outputs":["已确认订单"],"incremental_value":"锁定可交付商品","entry_condition":"买家提交订单","exit_condition":"库存已锁定","handoff":"仓配组接收已确认订单","service_scope":"订单服务","required_ec":["EC-EXAMPLE"]},{"id":"deliver","participants":["仓库专员","配送员","买家"],"stage_owner":"仓配组","inputs":["已确认订单"],"outputs":["签收记录"],"incremental_value":"买家取得商品","entry_condition":"仓库接单","exit_condition":"买家签收","handoff":"买家取得签收凭证","service_scope":"订单服务","required_ec":["EC-DELIVERY","EC-SIGN","EC-PLATFORM"]}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 购买到收货

## 关系

- parent: [VC-EXAMPLE](../VC/VC-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

履约组对买家签收负责。仓配组接收已确认订单，买家取得签收凭证。
