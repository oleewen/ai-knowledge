---
ontology:
  version: 1
  model_version: v2
  id: "APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL"
  type: "Application Service"
  title: "记录买家取消"
  description: "核实本人和可取消状态，提交后安排交接。"
  tags: ["application", "AS"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 记录买家取消

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: AC-CANCEL
- implemented_by: [APP-EXAMPLE/MS-EXAMPLE/API-CANCEL](API-CANCEL/API-CANCEL.md)

## 跨视角

- uses_to: [APP-EXAMPLE/MS-EXAMPLE/AS-REFUND](AS-REFUND.md)
- uses_to: [APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE](AS-RELEASE.md)

## 详细说明

设计样例 C01。买家入口传入身份、订单号和请求号。按 SR-CANCEL 检查本人及状态，调用 [订单](../../../business/DE/DE-EXAMPLE/DE-EXAMPLE.md) 的 cancelOrder，按 AB-CANCEL 在同一事务更新状态并保存取消记录。越权、已发货或回滚均无写入。重放返回原记录。

提交后按记录中的预占号查[库存释放](AS-RELEASE.md)，已支付再查[退款申请](AS-REFUND.md)。缺取消记录或必要回执时结果待核实。

**回执走查（虚构）**

两笔均为买家本人未发货订单。O1 待支付，取消记录 C1 和库存回执齐全后免退款。O2 已支付，假定额度与复核条件均满足。库存释放后，支付方首次应答超时。用原号 R2 查明未受理才重试，得到 A2。重放只返回 A2，直到收到到账凭证 P2 才能确认到账。分别移除取消记录、库存释放回执或适用的退款受理凭据再走查，缺证环节应显示待核实。

```yaml
orders:
  O1: {paid: false, cancel: C1, reservation: S1}
  O2: {paid: true, cancel: C2, reservation: S2, request: R2}
events:
  - {order: O1, cancel: C1}
  - {order: O1, released: S1}
  - {order: O2, cancel: C2}
  - {order: O2, released: S2}
  - {order: O2, request: R2, action: 超时}
  - {order: O2, request: R2, action: 查无受理}
  - {order: O2, request: R2, action: 重试, accepted: A2}
  - {order: O2, request: R2, action: 重放, existing: A2}
  - {order: O2, request: R2, action: 到账, credited: P2}
```
