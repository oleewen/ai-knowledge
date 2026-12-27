---
ontology:
  version: 1
  id: "BP-EXAMPLE"
  type: "Business Process"
  title: "买家取消订单"
  description: "交易核对取消记录、库存释放及适用的退款凭据。"
  tags: ["business", "BP"]
  timestamp: "2026-10-06T00:00:00+08:00"
  hierarchy: "BP"
---
<!-- markdownlint-disable-next-line MD025 -->
# 买家取消订单

## 关系

- parent: BS-EXAMPLE

## 跨视角

- (none)

## 详细说明

交易方通过[订单产品线](../../../product/PL/PL-EXAMPLE/PL-EXAMPLE.md)处理买家申请。以下为流程内步骤，系统承接见 UC-CANCEL。

| 步骤 | 交易方核对 | 去向 |
| --- | --- | --- |
| 申请取消 | 本人、未发货且待支付或已支付 | 不符则拒绝，不改订单。提交成功后保留原支付状态和取消记录 |
| 释放库存 | 按预占号查库存方回执 | 已支付另查退款，未支付免退款。两者都要核对库存 |
| 核实退款 | 按原请求号查支付方受理凭据，超时先查再重试 | 受理只证明申请已接收，到账另看支付方凭据 |
| 汇总 | 按订单号关联取消记录与适用回执 | 缺必要凭据时待核实，重复交接不新增业务结果 |
