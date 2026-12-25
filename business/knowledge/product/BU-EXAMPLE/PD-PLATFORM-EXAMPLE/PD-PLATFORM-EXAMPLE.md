---
ontology:
  version: 1
  id: "PD-PLATFORM-EXAMPLE"
  type: "Product"
  title: "示例技术服务型产品"
  description: "业务层首次定义的技术服务型 PD；平台服务目录内嵌，可声明消费 SYS。"
  tags: ["product", "PD"]
  timestamp: "2026-10-04T00:00:00+08:00"
  hierarchy: "PD"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例技术服务型产品

## 关系

- parent: [BU-EXAMPLE](../../../business/BU/BU-EXAMPLE.md)
- implements_to: TC-EXAMPLE

## 跨视角

- uses_to: SYS-EXAMPLE

## 详细说明

- 技术服务型 PD 由业务层首次定义；平台服务目录、服务等级、接入、限制、兼容与退出要求内嵌于此。
