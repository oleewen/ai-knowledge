---
ontology:
  version: 1
  model_version: v2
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
- implemented_by: [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE](API-EXAMPLE/API-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

示例实现定位为 CreateHandler.handle，归入模块 M2。由创建入口触发，按 AGG-EXAMPLE 引用组织领域实现。下表用于演练验收，未提供真实源码版本或运行证据。

| 承担范围 | 执行与保障 |
| --- | --- |
| AC-EXAMPLE C1 | 在进入事务前拒绝缺少业务标识的请求，返回缺参错误，不写表 |
| AC-EXAMPLE C2 | 在本地事务内按业务标识查 TBL-EXAMPLE。命中同一请求则返回已有结果，否则调用 AB-EXAMPLE 并写入 TBL-EXAMPLE。并发唯一冲突先回滚再查同一请求，其他写失败回滚并返回失败 |

无外部通知，无需跨系统补偿。调用方超时后可按原标识重试。仅看到写表声明时，拒绝路径与并发幂等仍待核实。
