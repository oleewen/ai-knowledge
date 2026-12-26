---
type: Documentation
title: 产品架构
---
# 产品架构

[返回 · 应用知识库](../README.md)

应用侧产品入口：无本层章，无本层实体。PL / BP / BR 业务层首次定义（本层不落）。系统定义 PD→可选 PM→FT→UC，SR 属于 PD。通过 AS 核对 API 入口。引用形式见[上游引用说明](../README.md#上游引用)。

目录与阅读顺序见本页。

## 章节

本视角无章。

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|

（本层无首次定义实体）

## 角色与入口

[FT-EXAMPLE](../../../system/knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md) 的 R1 经 [UC-EXAMPLE](../../../system/knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/UC-EXAMPLE.md) 追到 [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE](../application/MS-EXAMPLE/API-EXAMPLE.md) 和 [APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](../application/MS-EXAMPLE/AS-EXAMPLE.md)。[SR-EXAMPLE](../../../system/knowledge/product/SR/SR-EXAMPLE/SR-EXAMPLE.md) 仅有规则说明，尚未核实与 R1 或退款门槛的对应关系。

下表为设计走查。取消路径依据[系统取消条款](../../../system/DESIGN.md#取消订单条款)，客服路径为候选，真实权限配置、取消入口 ID 和运行结果待核实。

| 角色与渠道 | 场景与入口 | 条件与可观察结果 |
| --- | --- | --- |
| 买家客户端 | 创建 API → 创建 AS | 已认证且有创建权时检查[业务标识](../business/AGG-EXAMPLE/DE-EXAMPLE.md)，缺失拒绝且不写表，成功返回订单号 |
| 买家客户端 | 本人取消 API → 取消 AS | 非本人拒绝。未支付跳过退款，已支付查退款受理凭据，缺回执不能显示到账 |
| 客服工作台 | 强制取消入口 → 共用取消 AS | 单验强制取消权限，无权拒绝。买家入口不因此开放代办 |
| 支付消息调用方 | 退款消息入口 → 退款申请 AS | 验证来源和分发条件，未匹配单列缺口，不推定执行 |

按[应用设计](../../DESIGN.md)复查已支付订单取消引发的 4000 元退款。假定额度充足且身份适用，生效前门槛 5000 元可免复核，生效后 3000 元须[复核](../business/AGG-REFUND/DMS-REVIEW.md)。逐一追买家、客服与消息路径是否执行同一判断，分别核对主干、生产版本与灰度样本。纯技术操作可凭调用方和用途说明无业务 UC。
