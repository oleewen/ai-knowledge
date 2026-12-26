---
type: Documentation
title: 业务架构
---
# 业务架构

[返回 · 应用知识库](../README.md)

应用侧业务入口：按系统 AGG 引用组织 DE、VO，按需建立 DMS。BD、EC 和各级 BSD 由企业首次定义，DC 由业务层首次定义，BC→AB 系统首次定义。引用形式见[上游引用说明](../README.md#上游引用)。台账见下方「实体」节。

目录与阅读顺序见本页。

## 章节

本视角无章。

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| 1 | DE | DE-EXAMPLE | 订单 | [创建与状态](AGG-EXAMPLE/DE-EXAMPLE.md) |
| 2 | VO | VO-MONEY | 金额 | [跨聚合运算](VO-MONEY.md) |
| 3 | DMS | DMS-LIMIT | 可退额度 | [余额判断](AGG-REFUND/DMS-LIMIT.md) |
| 4 | DMS | DMS-REVIEW | 退款复核 | [门槛判断](AGG-REFUND/DMS-REVIEW.md) |

## 从入口核对行为

代码符号均为设计示例，真实源码、部署与消息送达未核实。系统定义行为与事件条件，应用记录判断落点。

- [创建入口](../application/MS-EXAMPLE/API-EXAMPLE.md) → [创建操作](../application/MS-EXAMPLE/AS-EXAMPLE.md) → 事务脚本 `createOrder` → [AB-EXAMPLE](../../../system/knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md)。DE 描述脚本操作的订单记录，无需领域类或 DMS。若导入任务直接写表，可能绕过业务标识检查，须另查调用点和拒绝用例。
- [AB-REFUND](../../../system/knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-REFUND/AB-REFUND.md) 先判额度，再判复核。两个 DMS 均不拥有 AB，任何单项判断通过都不能证明受理事件成立。角色差异见[产品场景](../product/README.md)。
