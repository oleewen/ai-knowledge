---
ontology:
  version: 1
  model_version: v2
  id: "SR-EXAMPLE"
  type: "System Rule"
  title: "示例系统规则"
  description: "创建订单前检查业务标识，缺失或空白时拒绝写入。"
  tags: ["product", "SR"]
  timestamp: "2026-12-27T00:56:53+00:00"
  hierarchy: "SR"
  rule_statements: "{\"clauses\": {}, \"basis\": \"FT-EXAMPLE R1\", \"uc\": \"UC-EXAMPLE\", \"entry\": \"AC-EXAMPLE\", \"condition\": \"授权通过后、开启事务前检查业务标识\", \"result\": \"标识有效则继续 C2\", \"exception\": \"缺失或空白则按 C1 拒绝，不写入\"}"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例系统规则

## 关系

- parent: [PD-EXAMPLE](../../PD/PD-EXAMPLE/PD-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

本设计样例将 [FT-EXAMPLE 的 R1](../../FT/FT-EXAMPLE/FT-EXAMPLE.md) 细化为创建前检查。适用于 [UC-EXAMPLE](../../UC/UC-EXAMPLE/UC-EXAMPLE.md) 的首次提交和重放，由 [AC-EXAMPLE 的 C1](../../../application/APP-EXAMPLE/MS-EXAMPLE/AC-EXAMPLE.md) 在授权通过后、开启事务前执行。

- 业务标识缺失、为空串或仅含空白字符时，返回缺参错误，不开启事务，不写入记录。
- 业务标识有效时，继续执行 C2 的创建或重放判断。通过本检查不能证明写入成功。

本规则仅用于创建请求，不决定退款是否需要复核。
