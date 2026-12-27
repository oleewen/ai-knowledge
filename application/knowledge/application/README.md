---
type: Documentation
title: 应用架构
---
# 应用架构

[返回 · 应用知识库](../README.md)

应用侧应用入口：AS / API SSOT；SYS/APP/MS 系统首次定义。业务解决方案 BS 由企业首次定义。实体台账见下方「实体」表。上游实体引用遵循[上游引用说明](../README.md#上游引用)。归档目标章 ∈ `chapters/`。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 接口管理 | [chapters/application-interface-management.md](chapters/application-interface-management.md) | API 目录、命名、认证、错误、版本 |

架构决策不进 chapters。adr/ 尚无决策要点。

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L5 | AS | APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE | 示例创建操作 | [APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md](APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) |
| L5 | AS | APP-EXAMPLE/MS-EXAMPLE/AS-REFUND | 核对退款申请 | [APP-EXAMPLE/MS-EXAMPLE/AS-REFUND.md](APP-EXAMPLE/MS-EXAMPLE/AS-REFUND.md) |
| L5 | AS | APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE | 核对库存释放 | [APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE.md](APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE.md) |
| L5 | AS | APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL | 记录买家取消 | [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL.md](APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL.md) |
| L5 | API | APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE | 示例 API：创建 | [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md](APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md) |
| L5 | API | APP-EXAMPLE/MS-EXAMPLE/API-CANCEL | 买家取消订单入口 | [APP-EXAMPLE/MS-EXAMPLE/API-CANCEL.md](APP-EXAMPLE/MS-EXAMPLE/API-CANCEL/API-CANCEL.md) |
