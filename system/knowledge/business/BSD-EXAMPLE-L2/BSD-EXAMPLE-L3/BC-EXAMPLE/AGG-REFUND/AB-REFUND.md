---
ontology:
  version: 1
  id: "AB-REFUND"
  type: "Aggregate Behavior"
  title: "示例退款受理"
  description: "申请金额不得超过可退余额。"
  tags: ["business", "AB"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "AB"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例退款受理

## 关系

- implements_to: [AGG-REFUND](AGG-REFUND.md)

## 跨视角

- (none)

## 详细说明

申请金额不得超过可退余额。按身份及生效时间选取门槛，达到门槛须先通过复核。额度不足则拒绝，规则未匹配则暂停处理。仅首次受理提交成功时成立“退款已受理”事件，待复核或重复申请不产生新事件。多个领域服务可参与判断，行为仍只归退款申请聚合。
