---
ontology:
  version: 1
  model_version: v2
  id: "UC-EXAMPLE"
  type: "Use Case"
  title: "示例用例"
  description: "用例。"
  tags: ["product", "UC"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "UC"
  sc_ref: "SC-EXAMPLE"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例用例

## 关系

- parent: [FT-EXAMPLE](../../FT/FT-EXAMPLE/FT-EXAMPLE.md)

## 跨视角

- uses_to: [AC-EXAMPLE](../../../application/APP-EXAMPLE/MS-EXAMPLE/AC-EXAMPLE.md)
- maps_to: [AB-EXAMPLE](../../../business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md)

## 详细说明

创建订单时，调用方提交业务标识。缺失时拒绝且不写入，首次创建成功后返回记录标识，同一请求重放返回同一结果。验收条件见 AC-EXAMPLE 的 C1、C2。
