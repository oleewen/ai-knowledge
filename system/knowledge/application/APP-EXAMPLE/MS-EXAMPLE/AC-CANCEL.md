---
ontology:
  version: 1
  model_version: v2
  id: "AC-CANCEL"
  type: "Application Capability"
  title: "取消与退款申请"
  description: "在订单服务内记录取消并按需向支付方申请退款。"
  tags: ["application", "AC"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 取消与退款申请

## 关系

- implements_to: [APP-EXAMPLE/MS-EXAMPLE](../../SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)
- implements_to: [SC-CANCEL](../../SC/SC-CANCEL/SC-CANCEL.md)

## 跨视角

- used_by: [UC-CANCEL](../../../product/UC/UC-CANCEL/UC-CANCEL.md)

## 详细说明

C01 · 买家提交订单号，按 SR-CANCEL 核对本人和可取消状态。按 AB-CANCEL 提交并返回前后状态与记录号。拒绝或回滚不写入，不发起释放或退款。

C03 · 按取消前状态分流。未支付免退款。已支付按原退款请求号核对支付方受理凭据，超时先查再重试，重复提交只受理一次。未查明则待核实。仅支付方可写支付账，到账另验。
