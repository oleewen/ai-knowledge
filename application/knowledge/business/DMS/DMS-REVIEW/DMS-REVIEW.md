---
ontology:
  version: 1
  id: "DMS-REVIEW"
  type: "Domain Service"
  title: "示例退款复核"
  description: "`RefundReview.decide` 按申请人身份和申请时间选择有效规则，将申请额与同币种门槛比较，返回须复核、免复核或规则未匹配。"
  tags: ["business", "DMS"]
  timestamp: "2026-12-26T20:21:00+08:00"
  hierarchy: "DMS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例退款复核

## 关系

- parent: AGG-REFUND

## 跨视角

- (none)

## 详细说明

`RefundReview.decide` 按申请人身份和申请时间选择有效规则，将申请额与同币种门槛比较，返回须复核、免复核或规则未匹配。未匹配不得自动放行。例见[角色与门槛](../../../product/README.md)。
