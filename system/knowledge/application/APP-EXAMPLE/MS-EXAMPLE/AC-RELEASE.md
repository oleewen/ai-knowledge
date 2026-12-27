---
ontology:
  version: 1
  model_version: v2
  id: "AC-RELEASE"
  type: "Application Capability"
  title: "请求释放预占库存"
  description: "取消提交后按预占号查库存回执。"
  tags: ["application", "AC"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 请求释放预占库存

## 关系

- implements_to: [APP-EXAMPLE/MS-EXAMPLE](../../SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)
- implements_to: [SC-CANCEL](../../SC/SC-CANCEL/SC-CANCEL.md)

## 跨视角

- used_by: [UC-CANCEL](../../../product/UC/UC-CANCEL/UC-CANCEL.md)

## 详细说明

C02 · 由已提交的取消记录触发。按订单号和预占号请求库存方释放，重复投递只释放一次。超时先核对原预占号再补偿，缺回执待核实。订单应用只记录回执，无权修改库存。
