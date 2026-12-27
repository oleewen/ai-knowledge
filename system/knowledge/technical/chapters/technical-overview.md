---
type: Architecture Chapter
tags: [architecture, chapter]
title: 技术概述
---
# 技术概述

[返回 · 技术架构](../README.md)

本系统的技术选用与例外。

> **技术架构 SSOT**：方案技术服务型 PL 与例外见业务层 technical · technical-overview；企业层 technical 的 technology-governance、engineering-and-devops 和 security 分别提供选型、研发工程和安全基准。中间件落地见 [中间件](technical-middleware.md)。

## 技术选用

示例订单系统拟选 PL-PLATFORM-EXAMPLE#subscribe 接收交付通知。按 TC-MESSAGE 对比更新标识重放能力和回执时延，核对重复通知风险、可用性目标和退出成本。选型需附压测及去重回放结果，当前待核实。应用另以 MW、CMP 登记实际绑定和运行证据。

## 技术例外

写相对方案/企业研发工程与安全标准的本系统偏离。
