---
ontology:
  version: 1
  model_version: v2
  id: "BS-TECH"
  type: "Business Solution"
  title: "技术服务"
  description: "提供公共通知平台，传递交付进度和签收通知。"
  tags: ["business", "BS"]
  timestamp: "2026-12-27T14:08:00+08:00"
  hierarchy: "BS"
  responsibility_org: "平台中心"
  service_scope: "提供公共通知平台，传递交付进度和签收通知。"
  effective_standard: "示例订单交接标准（按订单号核对交接结果）"
  ec_assignments: '[{"ec":"EC-PLATFORM","role":"主责","organization":"通知组","scope":"订单服务","service_users":"订阅方","requirement":"保存通知回执"},{"ec":"EC-DELIVERY","role":"协同","organization":"通知组","scope":"订单服务","service_users":"仓配组","requirement":"发送进度通知"},{"ec":"EC-SIGN","role":"使用","organization":"通知组","scope":"订单服务","service_users":"订阅方","requirement":"按签收记录发送通知"}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 技术服务

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

提供公共通知平台，传递交付进度和签收通知。
