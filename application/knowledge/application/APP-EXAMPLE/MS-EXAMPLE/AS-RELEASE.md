---
ontology:
  version: 1
  model_version: v2
  id: "APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE"
  type: "Application Service"
  title: "核对库存释放"
  description: "记录库存方按预占号返回的释放结果。"
  tags: ["application", "AS"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "AS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 核对库存释放

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: AC-RELEASE

## 跨视角

- used_by: [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL](AS-CANCEL.md)

## 详细说明

设计样例 C02。取消提交后由内部任务请求释放，按订单号、预占号匹配库存方回执。超时先查原预占号，确认未释放再补偿，重复投递只释放一次。订单应用不改库存。
