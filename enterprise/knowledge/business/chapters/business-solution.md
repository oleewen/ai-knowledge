---
type: Architecture Chapter
tags: [architecture, chapter]
title: 业务解决方案与能力分配
---
<!-- markdownlint-disable-next-line MD025 -->
# 业务解决方案与能力分配

[返回 · 业务架构](../README.md)

## 订单服务分配

交易、履约、物流三个业务板块与独立的技术服务方案平级。下表按四个 BS 的 `ec_assignments` 汇总订单服务范围，组织列为方案主责组织。具体服务对象、承接组和要求见方案主定义。

| 方案 | 组织 | 主责 | 协同 | 使用 |
| --- | --- | --- | --- | --- |
| [交易](../BS/BS-EXAMPLE.md) | 交易中心 | [核实订单状态](../EC/EC-EXAMPLE.md) | — | [组织订单交付](../EC/EC-DELIVERY.md) |
| [履约](../BS/BS-FULFILLMENT.md) | 履约中心 | [组织订单交付](../EC/EC-DELIVERY.md) | — | [回传包裹签收](../EC/EC-SIGN.md) |
| [物流](../BS/BS-LOGISTICS.md) | 物流中心 | [回传包裹签收](../EC/EC-SIGN.md) | [组织订单交付](../EC/EC-DELIVERY.md) | — |
| [技术服务](../BS/BS-TECH.md) | 平台中心 | [传递交付通知](../EC/EC-PLATFORM.md) | [组织订单交付](../EC/EC-DELIVERY.md) | [回传包裹签收](../EC/EC-SIGN.md) |

按角色分别汇总 EC 责任域，主责与协同取并集去重得到承担域。例如技术服务使用签收记录，签收能力所在的三级子域不因此计入承担域。

## 手工与数字化边界

以下演示交接分工。交易由订单专员核实异常，数字化环节传递已确认订单并展示进度。履约由仓库专员接单，按订单汇集包裹记录。物流由配送员现场交付，按包裹回传签收凭证。技术服务自动发送通知并保存回执，通知组可手工核查异常，不能代替配送员确认签收。

交接前先核对[业务身份契约](business-identity.md)。实际执行方式与运行结果须另查业务规程和运行记录。
