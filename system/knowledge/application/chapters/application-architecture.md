---
type: Architecture Chapter
tags: [architecture, chapter]
title: 应用架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 应用架构

[返回 · 应用架构](../README.md)

本系统的应用与微服务。

> **应用架构 SSOT**：系统上下文见企业层应用全景（application-landscape），分层禁则见参考架构（reference-architecture）。职责边界、服务能力矩阵、演进路线见业务层 application · application-architecture。

## 应用

从 [应用实体台账](../README.md) 定位 APP 正文，说明各应用在本系统中的职责。编号、名称及 `implements_to` 关系仅作实体的派生摘要，关系变化先更新对应实体，再同步本章。

### 订单创建的适用范围

订单系统 [SYS-EXAMPLE](../SYS-EXAMPLE/SYS-EXAMPLE.md) 的订单应用 [APP-EXAMPLE](../SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md) 在[订单创建](../SC/SC-EXAMPLE/SC-EXAMPLE.md)场景引用企业应用架构原则（architecture-principles）`AA-01`。按企业集成架构（integration-architecture）检查调用方的写入路径，按架构治理（architecture-governance）核对例外。

**虚构例外走查**。以企业主责事项 `GAP-ORDER-01` 的批准摘要和批次回执为例。

| 样例依据 | 可核对的范围与结果 |
| --- | --- |
| 企业架构责任方批准单 EX-01 | 仅允许东区旧接入方于 2026-12-01 至 2026-12-31（含）直接写入订单应用的导入暂存表。禁止写正式订单表，须逐批对账 |
| 2026-12-12 批次 B12 回执 | 写入审计仅见暂存表，订单应用经正常创建入口处理。对账单 B12 显示输入与处理结果逐笔相符，补偿措施已核验，该批次例外适用 |

其他批次和真实运行待核实。期满由企业架构责任方复评，若仍直接写入且无新批准，按原条款判为不符合。

## 微服务

从 [微服务实体台账](../README.md) 定位 MS 正文，说明服务如何协作。`implements_to` 与 `maps_to` 以 MS 实体为准，本章引用并解释，不另维护关系定义。
