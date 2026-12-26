---
ontology:
  version: 1
  id: "TBL-REPLAY"
  type: "Data Table"
  title: "示例重放进度表"
  description: "只保存任务游标，不承载业务属性。"
  tags: ["data", "TBL"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "TBL"
  exemption_reason: 仅保存重放游标，无业务实体映射
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例重放进度表

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

样例 DDL V1 为 `CREATE TABLE replay (job VARCHAR(32) PRIMARY KEY, cursor_id BIGINT NOT NULL)`。

投影任务启动时读取，快照写成功后才推进游标。失败按原游标重放。仅任务账号可读写，任务退役后清理。
