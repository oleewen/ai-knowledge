---
ontology:
  version: 1
  id: "MW-EXAMPLE"
  type: "Middleware"
  title: "示例中间件绑定"
  description: "示例主库连接，承载创建与回源。"
  tags: ["technical", "MW"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "MW"
  evidence_status: UNVERIFIED
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例中间件绑定

## 关系

- implements_to: APP-EXAMPLE
- implements_to: TC-EXAMPLE
- implemented_by: [CMP-EXAMPLE](CMP-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

样例测试配置由环境变量 DB_TIMEOUT_MS 提供，值为 800 毫秒。主库不可用时创建无法确认提交，回源查询也受阻。超时后先按业务标识查证结果，避免盲目重试。
