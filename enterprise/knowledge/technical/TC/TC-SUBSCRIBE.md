---
ontology:
  version: 1
  model_version: v2
  id: "TC-SUBSCRIBE"
  type: "Technical Capability"
  title: "消息订阅"
  description: "按主题接收通知，核对更新标识并返回回执。"
  tags: ["technical", "TC"]
  timestamp: "2026-12-27T14:20:00+08:00"
  hierarchy: "TC"
---
<!-- markdownlint-disable-next-line MD025 -->
# 消息订阅

## 关系

- parent: [TC-MESSAGE](TC-MESSAGE.md)

## 跨视角

- (none)

## 详细说明

订阅是消息服务的子能力。重复投递时按同一更新标识核对已处理结果。供给范围须查服务条目，不能沿父子关系推断。
