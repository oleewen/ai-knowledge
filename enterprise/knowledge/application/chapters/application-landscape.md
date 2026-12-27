---
type: Architecture Chapter
tags: [architecture, chapter]
title: 应用全景
---
<!-- markdownlint-disable-next-line MD025 -->
# 应用全景

[返回 · 应用架构](../README.md)

## 系统上下文

画 C4 L1 时，以订单系统为边界，外侧标出提交订单的调用方和参与协作的外部系统。箭头从调用方指向接收方，注明业务意图和跨越的信任边界。应用内模块留给[分层结构](reference-architecture.md#分层结构)。

## 原则适用范围

按[跨系统访问](architecture-principles.md#跨系统访问)的条款号 `AA-01` 搜索可读系统库的应用架构章，在「应用」下查 SYS 和 APP，再沿 APP 的 `implements_to` 核对归属。仅汇总明确引用该条款的场景。

交易方案样例中，订单创建涉及订单系统和订单应用。清单由系统侧引用派生，仅覆盖该样例。未接入的系统、其他应用与生产部署待核实。
