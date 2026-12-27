---
type: Domain Architecture
id: DOMAIN-EXAMPLE
title: 示例业务域架构
---
# DOMAIN-EXAMPLE

对应 knowledge 实体 **BD-EXAMPLE**。不在此定义新 ID。

## 1. 支撑的价值链

- [VC-EXAMPLE](../knowledge/business/VC/VC-EXAMPLE.md)

## 2. 各级子域如何支撑

示例链，不新造 ID。BD-EXAMPLE 支撑 VC-EXAMPLE；EC-EXAMPLE 归属 BSD-EXAMPLE，购买确认与取消受理阶段共用 EC-EXAMPLE。

| 角色 | ID | 关系 |
| --- | --- | --- |
| 业务域 | [BD-EXAMPLE](../knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md) | `supports_to` VC-EXAMPLE；`children` BSD-EXAMPLE |
| 一级子域 | [BSD-EXAMPLE](../knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md) | `parent` BD-EXAMPLE |
| 二级子域 | [BSD-EXAMPLE-L2](../knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE-L2.md) | `parent` BSD-EXAMPLE |
| 三级子域 | [BSD-EXAMPLE-L3](../knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE-L3.md) | `parent` BSD-EXAMPLE-L2 |
| 能力 | [EC-EXAMPLE](../knowledge/business/EC/EC-EXAMPLE.md) | `maps_to` BSD-EXAMPLE；由 VS-PURCHASE 的 confirm 和 VS-CANCEL 的 cancel 阶段引用 |

## 3. 范围 / 非范围

- 范围：该 BD 及其各级子域的企业级能力归属
- 非范围：方案正文、系统需求

