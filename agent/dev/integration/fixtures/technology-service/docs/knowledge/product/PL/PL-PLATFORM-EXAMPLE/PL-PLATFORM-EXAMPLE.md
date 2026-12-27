---
ontology:
  version: 1
  model_version: v2
  supply_mode: self_built
  capability_refs: ["TC-MESSAGE"]
  service_catalog: ["publish", "subscribe"]
  service_level: "月可用性目标 99.9%"
  service_access: "向平台中心申请主题权限"
  service_constraints: "仅限内网，订阅方按更新标识去重"
  compatibility: "v2 保留更新标识"
  exit_conditions: "核清回执和积压后撤权"
  id: "PL-PLATFORM-EXAMPLE"
  type: "Product Line"
  title: "示例技术服务型产品线"
  description: "业务层首次定义的技术服务型 PL；平台服务目录内嵌。"
  tags: ["product", "PL"]
  timestamp: "2026-10-04T00:00:00+08:00"
  hierarchy: "PL"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例技术服务型产品线

## 关系

- parent: BS-TECH

## 跨视角

- (none)

## 详细说明

- 技术服务型 PL 由业务层首次定义；平台服务目录、服务等级、接入、限制、兼容与退出要求内嵌于此。

隔离样例。publish 发布交付通知，subscribe 投递并记录回执。运行未核实。
