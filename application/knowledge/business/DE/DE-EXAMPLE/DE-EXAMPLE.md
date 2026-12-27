---
ontology:
  version: 1
  id: "DE-EXAMPLE"
  type: "Domain Entity"
  title: "示例订单"
  description: "订单号唯一标识订单，业务标识不可变。"
  tags: ["business", "DE"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "DE"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例订单

## 关系

- parent: AGG-EXAMPLE

## 跨视角

- (none)

## 详细说明

订单号唯一标识订单，业务标识不可变。事务脚本 `createOrder` 先用 `requireBusinessId` 拒绝缺失或空白标识，再用 [VO-MONEY](../../VO/VO-MONEY/VO-MONEY.md) 校验应付额，落库为待支付。失败不写表。`confirmPayment` 仅将待支付订单转为已支付，`cancelOrder` 校验本人和可取消状态后转为已取消，已取消订单不得再次支付。
