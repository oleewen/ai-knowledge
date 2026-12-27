---
ontology:
  version: 1
  model_version: v2
  id: "AC-EXAMPLE"
  type: "Application Capability"
  title: "示例创建能力"
  description: "示例创建能力。"
  tags: ["application", "AC"]
  timestamp: "2026-12-27T00:56:53+00:00"
  hierarchy: "AC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例创建能力

## 关系

- implements_to: [SC-EXAMPLE](../../SC/SC-EXAMPLE/SC-EXAMPLE.md)
- implements_to: [APP-EXAMPLE/MS-EXAMPLE](../../SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)

## 跨视角

- used_by: [UC-EXAMPLE](../../../product/UC/UC-EXAMPLE/UC-EXAMPLE.md)

## 详细说明

示例约定沿用 [FT-EXAMPLE](../../../product/FT/FT-EXAMPLE/FT-EXAMPLE.md) 的 R1。已授权调用方提交创建请求，只允许新增 ENT-EXAMPLE 或读取本次创建结果，不负责下游通知。以下为验收条件，未给出时延指标。

| 条款 | 条件 | 可观察结果 |
| --- | --- | --- |
| C1 | 创建前检查业务标识，标识缺失 | 拒绝请求，返回缺参错误，数据不变 |
| C2 | 标识有效，首次提交或同一请求重放 | 首次原子写入并返回记录标识，重放返回同一结果，失败回滚 |
