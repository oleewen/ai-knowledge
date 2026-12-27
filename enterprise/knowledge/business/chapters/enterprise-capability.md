---
type: Architecture Chapter
tags: [architecture, chapter]
title: 企业能力
---
<!-- markdownlint-disable-next-line MD025 -->
# 企业能力

[返回 · 业务架构](../README.md)

## 能力清单

每项 EC 唯一归属一个 BD 或任一级 BSD。子能力限于父能力责任域或其后代域，跨域使用或支撑不改变归属。按 EC 的 `maps_to` 查[业务域划分](business-domain-division.md)。

- [核实订单状态](../EC/EC-EXAMPLE.md)同时支持购买确认和取消受理。沿两个阶段的 `required_ec` 找到[购买到收货](../VS/VS-PURCHASE.md)和[取消到退款](../VS/VS-CANCEL.md)，两条流都属于[示例价值链](../VC/VC-EXAMPLE.md)。
- 购买到收货的 `deliver` 阶段需要[组织订单交付](../EC/EC-DELIVERY.md)、[回传包裹签收](../EC/EC-SIGN.md)和[传递交付通知](../EC/EC-PLATFORM.md)。按订单服务范围查[方案分配](business-solution.md#订单服务分配)。

## 成熟度评估

分别核查能否取得包裹凭证、识别重复回传并核齐整单。只有通知回执时，签收能力的运行效果仍待核实。
