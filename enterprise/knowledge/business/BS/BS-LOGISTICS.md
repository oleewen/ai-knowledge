---
ontology:
  version: 1
  model_version: v2
  id: "BS-LOGISTICS"
  type: "Business Solution"
  title: "物流"
  description: "安排包裹配送，向履约方回传签收记录。"
  tags: ["business", "BS"]
  timestamp: "2026-12-27T14:08:00+08:00"
  hierarchy: "BS"
  responsibility_org: "物流中心"
  service_scope: "安排包裹配送，向履约方回传签收记录。"
  effective_standard: "示例订单交接标准（按订单号核对交接结果）"
  ec_assignments: '[{"ec":"EC-SIGN","role":"主责","organization":"配送组","scope":"订单服务","service_users":"仓配组","requirement":"按包裹回传签收凭证"},{"ec":"EC-DELIVERY","role":"协同","organization":"配送组","scope":"订单服务","service_users":"仓配组","requirement":"接收配送任务并反馈进度"}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 物流

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

安排包裹配送，向履约方回传签收记录。
