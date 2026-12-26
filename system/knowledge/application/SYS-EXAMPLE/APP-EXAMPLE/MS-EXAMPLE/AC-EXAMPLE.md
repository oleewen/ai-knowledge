---
ontology:
  version: 1
  id: "AC-EXAMPLE"
  type: "Application Capability"
  title: "示例创建能力"
  description: "示例创建能力。"
  tags: ["application", "AC"]
  timestamp: "2026-12-25T00:00:00+08:00"
  hierarchy: "AC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例创建能力

## 关系

- implements_to: [APP-EXAMPLE/MS-EXAMPLE](MS-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

示例约定沿用 [FT-EXAMPLE](../../../../product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md) 的 R1。已授权调用方提交创建请求，只允许新增 ENT-EXAMPLE 或读取本次创建结果，不负责下游通知。以下为验收条件，未给出时延指标。

| 条款 | 条件 | 可观察结果 |
| --- | --- | --- |
| C1 | 创建前检查业务标识，标识缺失 | 拒绝请求，返回缺参错误，数据不变 |
| C2 | 标识有效，首次提交或同一请求重放 | 首次原子写入并返回记录标识，重放返回同一结果，失败回滚 |
