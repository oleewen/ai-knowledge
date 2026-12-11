---
ontology:
  schema_version: 1
  full_id: "AGG-EXAMPLE"
  type: "Aggregate"
  title: "示例聚合"
  description: "聚合根。"
  tags: ["business", "AGG"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "AGG"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例聚合

## 关系

- implements_to: [BC-EXAMPLE](../BC-EXAMPLE.md)
- implemented_by: [AB-EXAMPLE](AB-EXAMPLE.md)

## 跨视角

- mapped_by:
  - [APP-EXAMPLE/MS-EXAMPLE](../../../../../application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)
  - [ENT-EXAMPLE](../../../../../data/MDG-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md)

## 详细说明

- 聚合根。
