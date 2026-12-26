---
ontology:
  version: 1
  id: "APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE"
  type: "Application Service"
  title: "示例创建操作"
  description: "示例创建操作。"
  tags: ["application", "AS"]
  timestamp: "2026-12-25T00:00:00+08:00"
  hierarchy: "AS"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例创建操作

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: AC-EXAMPLE
- implemented_by: [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE](API-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

调用 AB-EXAMPLE，实际写入 TBL-EXAMPLE。按 AGG-EXAMPLE 引用组织领域实现。
