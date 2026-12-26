---
ontology:
  version: 1
  id: "MW-CACHE"
  type: "Middleware"
  title: "示例缓存绑定"
  description: "提供查询快照的外部键值服务。"
  tags: ["technical", "MW"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "MW"
  evidence_status: UNVERIFIED
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例缓存绑定

## 关系

- implements_to: APP-EXAMPLE
- implemented_by: [CMP-EXAMPLE](../MW-EXAMPLE/CMP-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

样例测试环境变量 CACHE_TTL_SECONDS 为 600，单位秒。缓存故障时查询限流回源，投影任务暂停推进游标。创建路径不访问缓存。实际集群、覆盖配置与部署版本未核实。
