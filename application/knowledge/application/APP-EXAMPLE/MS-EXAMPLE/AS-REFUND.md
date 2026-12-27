---
ontology:
  version: 1
  model_version: v2
  id: "APP-EXAMPLE/MS-EXAMPLE/AS-REFUND"
  type: "Application Service"
  title: "核对退款申请"
  description: "按原请求号查支付方受理凭据。"
  tags: ["application", "AS"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 核对退款申请

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: AC-CANCEL

## 跨视角

- used_by: [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL](AS-CANCEL.md)

## 详细说明

设计样例 C03。取消提交后由内部任务检查原支付状态。未支付按 SR-CANCEL 免退款。已支付先核对 AB-REFUND 的额度和复核条件，通过后提交。超时先查原退款请求号，已受理则复用凭据，确认未受理才以原号重试，仍不明转人工。订单方不改支付账，受理不等于到账。
