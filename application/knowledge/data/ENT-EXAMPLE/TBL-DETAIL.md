---
ontology:
  version: 1
  id: "TBL-DETAIL"
  type: "Data Table"
  title: "示例扩展表"
  description: "按主键扩展同一逻辑实体。"
  tags: ["data", "TBL"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "TBL"
  projection_target: ENT-EXAMPLE
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例扩展表

## 关系

- implements_to: ENT-EXAMPLE

## 跨视角

- (none)

## 详细说明

样例 DDL V1 为 `CREATE TABLE item_detail (id BIGINT PRIMARY KEY REFERENCES item(id), reason VARCHAR(64))`。

样例导入任务按已有 id 更新或插入原因，投影任务读取。每条主记录最多一条扩展，缺行表示原因未知。创建操作未声明写此表。
