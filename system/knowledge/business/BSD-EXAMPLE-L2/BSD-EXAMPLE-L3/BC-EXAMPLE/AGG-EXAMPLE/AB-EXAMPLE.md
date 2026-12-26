---
ontology:
  version: 1
  id: "AB-EXAMPLE"
  type: "Aggregate Behavior"
  title: "示例聚合行为"
  description: "系统层聚合行为示例。"
  tags: ["business", "AB"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "AB"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例聚合行为

## 关系

- implements_to: [AGG-EXAMPLE](AGG-EXAMPLE.md)

## 跨视角

- mapped_by: [UC-EXAMPLE](../../../../../product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/UC-EXAMPLE.md)

## 详细说明

创建订单示例。按 [FT-EXAMPLE 的 R1](../../../../../product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md) 检查业务标识，缺失则拒绝。首次创建提交成功才成立“订单已创建”事件，回滚或同一请求重放均不新增事件。事务脚本可直接实现该行为，无需 DMS。事件成立不证明消息已送达。
