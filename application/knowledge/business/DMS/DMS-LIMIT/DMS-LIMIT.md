---
ontology:
  version: 1
  id: "DMS-LIMIT"
  type: "Domain Service"
  title: "示例可退额度"
  description: "`RefundLimit.check` 读取订单实付额、历史已退总额与本次申请额，按 [VO-MONEY](../../VO/VO-MONEY/VO-MONEY.md) 相减得到余额。"
  tags: ["business", "DMS"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "DMS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例可退额度

## 关系

- parent: AGG-REFUND

## 跨视角

- (none)

## 详细说明

`RefundLimit.check` 读取订单实付额、历史已退总额与本次申请额，按 [VO-MONEY](../../VO/VO-MONEY/VO-MONEY.md) 相减得到余额。申请额为正且不超过余额时返回允许及余额，否则拒绝并返回原因。币种不一致时停止计算。
