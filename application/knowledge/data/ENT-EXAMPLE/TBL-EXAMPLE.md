---
ontology:
  version: 1
  id: "TBL-EXAMPLE"
  type: "Data Table"
  title: "示例数据表"
  description: "创建操作写入业务标识，管理责任由上游 DD 核实。"
  tags: ["data", "TBL"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "TBL"
  projection_target: ENT-EXAMPLE
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例数据表

## 关系

- implements_to: ENT-EXAMPLE

## 跨视角

- (none)

## 详细说明

样例 DDL V1 为 `CREATE TABLE item (id BIGINT PRIMARY KEY, biz_id VARCHAR(64) NOT NULL UNIQUE)`。

[APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](../../application/APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) 写入，投影任务按 id 读取。唯一键阻止重复写入，非空约束不能拒绝空字符串。入口校验需另查源码。
