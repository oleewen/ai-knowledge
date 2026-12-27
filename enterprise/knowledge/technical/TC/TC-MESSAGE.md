---
ontology:
  version: 1
  model_version: v2
  id: "TC-MESSAGE"
  type: "Technical Capability"
  title: "消息服务"
  description: "异步传递通知并核对订阅回执。"
  tags: ["technical", "TC"]
  timestamp: "2026-12-27T14:20:00+08:00"
  hierarchy: "TC"
  platform_admission: "重试保留更新标识，能追溯订阅回执"
  platform_recommendation: "交付进度通知优先采用支持幂等重放的 v2 接口"
  platform_retirement: "迁完存量订阅并核对回执后停用 v1"
  platform_exceptions: ["v1 过渡须由企业审批，记录范围、补偿去重和到期日，到期复核"]
---
<!-- markdownlint-disable-next-line MD025 -->
# 消息服务

## 关系

- children: [TC-SUBSCRIBE](TC-SUBSCRIBE.md)

## 跨视角

- (none)

## 详细说明

示例准入条件适用于异步通知。无供给时仍保留能力和政策。例外条款说明申请条件，实际批准记录待核实。
