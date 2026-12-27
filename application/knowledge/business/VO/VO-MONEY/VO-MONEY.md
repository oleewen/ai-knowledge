---
ontology:
  version: 1
  id: "VO-MONEY"
  type: "Value Object"
  title: "示例金额"
  description: "金额由币种和非负整数分组成，两者相同即等值。"
  tags: ["business", "VO"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "VO"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例金额

## 关系

- implements_to: BC-EXAMPLE

## 跨视角

- (none)

## 详细说明

金额由币种和非负整数分组成，两者相同即等值。`Money.of` 拒绝空币种、负数和小数分，`Money.subtract` 拒绝跨币种或负余额。AGG-EXAMPLE 的[订单](../../DE/DE-EXAMPLE/DE-EXAMPLE.md)记录应付额，AGG-REFUND 的[额度判断](../../DMS/DMS-LIMIT/DMS-LIMIT.md)复用同一值类型，无独立持久化身份。
