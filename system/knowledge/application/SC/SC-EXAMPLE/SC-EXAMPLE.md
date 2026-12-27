---
ontology:
  version: 1
  model_version: v2
  id: "SC-EXAMPLE"
  type: "System Capability"
  title: "示例订单创建能力"
  description: "校验创建请求，在重复提交时返回同一记录标识。"
  tags: ["application", "SC"]
  timestamp: "2026-12-27T00:56:53+00:00"
  hierarchy: "SC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例订单创建能力

## 关系

- implemented_by: [FT-EXAMPLE](../../../product/FT/FT-EXAMPLE/FT-EXAMPLE.md)
- implemented_by: [AC-EXAMPLE](../../APP-EXAMPLE/MS-EXAMPLE/AC-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

本设计样例的能力仅归属 [SYS-EXAMPLE](../../SYS-EXAMPLE/SYS-EXAMPLE.md)。已授权调用方提交订单创建请求后，系统按以下条件验收。下游通知与退款不在本能力范围内。

| 场景 | 应有结果 | 承担条款 |
| --- | --- | --- |
| 请求缺少业务标识 | 按 [SR-EXAMPLE](../../../product/SR/SR-EXAMPLE/SR-EXAMPLE.md) 拒绝，数据保持不变 | AC-EXAMPLE C1 |
| 首次提交有效请求 | 原子写入并返回记录标识，失败时回滚 | AC-EXAMPLE C2 |
| 重放同一成功请求 | 返回原记录标识，不重复创建 | AC-EXAMPLE C2 |

只验证首次成功写入，仍无法确认拒绝、回滚和重放行为。
