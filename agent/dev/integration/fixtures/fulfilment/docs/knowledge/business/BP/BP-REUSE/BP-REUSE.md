---
ontology:
  version: 1
  model_version: v2
  id: "BP-REUSE"
  type: "Business Process"
  title: "履约核对交易进度"
  description: "履约复用交易的订单产品线。"
  tags: ["business", "BP"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "BP"
  steps: '[{"id":"view","kind":"execute","act":"ACT-VIEW","actor":"仓配组","mode":"auto","condition":"已接单","completion":"已核对","candidate_pl":["PL-EXAMPLE"],"selected_pl":["PL-EXAMPLE"],"next":["end"]},{"id":"end","kind":"terminate","outcome":"完成"}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 履约核对交易进度

## 关系

- parent: BS-FULFILLMENT

## 跨视角

- (none)

## 详细说明

仅演练跨方案选用。履约查询交易订单进度，不获得产品归属。
