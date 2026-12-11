---
ontology:
  schema_version: 1
  full_id: "APP-EXAMPLE"
  type: "Application"
  title: "示例应用"
  description: "应用，代码仓库与部署单元。"
  tags: ["application", "APP"]
  timestamp: "2026-06-21T00:00:00+08:00"
  hierarchy: "APP"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例应用

## 关系

- implements_to: [SYS-EXAMPLE](../SYS-EXAMPLE.md)
- implemented_by: [APP-EXAMPLE/MS-EXAMPLE](MS-EXAMPLE/MS-EXAMPLE.md)
- supports_to: [BC-EXAMPLE](../../../business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md)

## 跨视角

- uses_to:
  - [DS-EXAMPLE](../../../data/MDG-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md)
  - MW-EXAMPLE

## 详细说明

- 应用，代码仓库与部署单元。
