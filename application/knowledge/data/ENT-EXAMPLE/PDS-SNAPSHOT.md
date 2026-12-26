---
ontology:
  version: 1
  id: "PDS-SNAPSHOT"
  type: "Physical Data Structure"
  title: "示例查询快照"
  description: "按业务记录编号组织的缓存文档。"
  tags: ["data", "PDS"]
  timestamp: "2026-12-26T12:21:04Z"
  hierarchy: "PDS"
  projection_target: ENT-EXAMPLE
  projection_kind: snapshot
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例查询快照

## 关系

- implements_to: ENT-EXAMPLE

## 跨视角

- (none)

## 详细说明

投影任务把两表联查结果按 `item:v1:{id}` 覆盖写为 JSON，查询客户端按键读取 bizId 和 reason。缓存条目到期或失效后回源重建，禁止反向更新主表。过期配置见[缓存绑定](../../technical/MW-CACHE/MW-CACHE.md)。
