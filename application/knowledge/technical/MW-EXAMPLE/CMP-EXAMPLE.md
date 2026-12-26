---
ontology:
  version: 1
  id: "CMP-EXAMPLE"
  type: "Component"
  title: "示例组件"
  description: "封装主库访问与可选缓存访问。"
  tags: ["technical", "CMP"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "CMP"
  evidence_status: UNVERIFIED
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例组件

## 关系

- implements_to: APP-EXAMPLE
- implements_to: [MW-EXAMPLE](MW-EXAMPLE.md)
- implements_to: [MW-CACHE](../MW-CACHE/MW-CACHE.md)

## 跨视角

- (none)

## 详细说明

- maven_coordinates: org.example:example-client:1.0.0
- 示例实现定位为 ExampleClient.save 和 ExampleClient.load。创建操作只复用 save 写主库，查询用 load 先查缓存再回源，投影任务复用连接管理。事务由调用方控制。
- 目录只选一个归档位置。两个绑定共用一份组件身份。普通驱动版本从依赖清单读取，不单建组件。源码与运行版本未核实。
