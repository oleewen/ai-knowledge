---
ontology:
  version: 1
  id: "BP-EXAMPLE"
  type: "Business Process"
  title: "示例业务流程"
  description: "示例 BP；ST 步骤内嵌，控制节点无需独立 ACT。"
  tags: ["business", "BP"]
  timestamp: "2026-10-06T00:00:00+08:00"
  hierarchy: "BP"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例业务流程

## 关系

- parent: [BU-EXAMPLE](../BU-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

- BP 可复用；ST 内嵌于 BP，可引用 ACT、RR、控制条件与去向。控制节点无需虚构 ACT 或 DC；本示例的步骤在正文或结构化属性中维护，不生成独立 ST 或 BSP 实体文件。
