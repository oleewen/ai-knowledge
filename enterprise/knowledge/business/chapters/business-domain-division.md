---
type: Architecture Chapter
tags: [architecture, chapter]
title: 业务域划分
---
# 业务域划分

[返回 · 业务架构](../README.md)

**结论**：企业级 BD 与各级 BSD 按价值链与能力定界。能力见 [企业能力](enterprise-capability.md)；价值链见 [价值链与价值流](value-chain-and-stream.md)。

域分类与入口在本章维护；职责、边界与能力映射以各 `BD-*.md`、`BSD-*.md` 与 `EC-*.md` 为准。

## 域分类与入口

核心域直接实现价值环节，支撑域横跨价值环节提供支撑，通用域承载跨业务复用能力。下表仅演示现有实体；子域数按各类业务域下已登记的各级 BSD 主定义去重统计。

| 域类型 | 业务域 | 子域数 | 能力入口 |
|--------|--------|-------:|----------|
| 核心域 | [BD-EXAMPLE](../BD/BD-EXAMPLE/BD-EXAMPLE.md) | 3 | [业务子域](#业务子域) · [企业能力](enterprise-capability.md) |
| 支撑域 | —（示例未登记） | 0 | — |
| 通用域 | —（示例未登记） | 0 | — |

通用域按业务需要明确自建、外购或集成方式；已确认的建设约束写入对应实体，技术平台登记见[技术架构](../../technical/README.md)。

## 业务子域

| 业务域 | 业务子域 | 职责 | 边界 | 能力 |
|---|---|---|---|---|
| [BD-EXAMPLE](../BD/BD-EXAMPLE/BD-EXAMPLE.md) | [BSD-EXAMPLE](../BD/BD-EXAMPLE/BSD-EXAMPLE.md) | 承担 EC-EXAMPLE | 挂在 BD-EXAMPLE 下 | [EC-EXAMPLE](../EC/EC-EXAMPLE.md) |
| [BD-EXAMPLE](../BD/BD-EXAMPLE/BD-EXAMPLE.md) | [BSD-EXAMPLE-L2](../BD/BD-EXAMPLE/BSD-EXAMPLE-L2.md) | — | 上级为 BSD-EXAMPLE | [组织订单交付](../EC/EC-DELIVERY.md) |
| [BD-EXAMPLE](../BD/BD-EXAMPLE/BD-EXAMPLE.md) | [BSD-EXAMPLE-L3](../BD/BD-EXAMPLE/BSD-EXAMPLE-L3.md) | — | 上级为 BSD-EXAMPLE-L2 | [回传包裹签收](../EC/EC-SIGN.md) |

[传递交付通知](../EC/EC-PLATFORM.md)直接归属 BD-EXAMPLE。业务子域从各 `BD-*` 目录下钻；域与能力映射见各 `BSD-*.md` 与 `EC-*.md`，汇总冲突以实体正文为准。

## 业务域关系图

以核实订单状态为例展示能力归属。

```mermaid
graph TB
    subgraph 核心域["核心域"]
        BD_EXAMPLE["BD-EXAMPLE"]
    end
    BD_EXAMPLE --> BSD_EXAMPLE["BSD-EXAMPLE"]
    BSD_EXAMPLE --> BSD_L2["BSD-EXAMPLE-L2"]
    BSD_L2 --> BSD_L3["BSD-EXAMPLE-L3"]
    EC["EC-EXAMPLE"] -->|责任域| BSD_EXAMPLE
```
