---
type: Architecture Chapter
tags: [architecture, chapter]
title: 价值链与价值流
---
<!-- markdownlint-disable-next-line MD025 -->
# 价值链与价值流

[返回 · 业务架构](../README.md)

## 价值环节

交易中心对[示例价值链](../VC/VC-EXAMPLE.md)的整体结果负责。价值流阶段（VSS）内嵌在 VS 中，以宿主 ID 和阶段局部标识定位。

- [购买到收货](../VS/VS-PURCHASE.md)由履约组负责。订单组在 `confirm` 锁定库存，仓配组在 `deliver` 接收已确认订单并跟踪至买家签收。
- [取消到退款](../VS/VS-CANCEL.md)由售后组负责。订单组在 `cancel` 确认退款资格，结算组在 `refund` 核对退款到账。

### 域对齐

两个入口都需要[核实订单状态](../EC/EC-EXAMPLE.md)。按阶段的 `required_ec` 查[企业能力](enterprise-capability.md)，再由能力的责任域定位[业务子域](business-domain-division.md#业务子域)。

## 竞争壁垒

逐件查询是[获批目标](enterprise-strategy.md#业务目标)。判断它能否形成差异化优势，还需核对查询覆盖率和买家反馈。
