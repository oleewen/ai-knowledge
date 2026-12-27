---
ontology:
  version: 1
  model_version: v2
  id: "APP-EXAMPLE/MS-EXAMPLE/API-CANCEL"
  type: "API Endpoint"
  title: "买家取消订单入口"
  description: "按订单号提交买家取消请求。"
  tags: ["application", "API"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "API"
---
<!-- markdownlint-disable-next-line MD025 -->
# 买家取消订单入口

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL](../AS-CANCEL.md)

## 跨视角

- maps_to: UC-CANCEL

## 详细说明

设计样例，部署未核实。POST /v1/orders/{orderId}/cancel 校验登录身份，只调用 AS-CANCEL。未登录返回 401，越权返回 403，状态不符返回 409，均不写入。成功返回取消记录号和交接进度。超时以原请求号查询，重放不新增取消记录。
