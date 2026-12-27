---
type: Documentation
title: 应用架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 应用架构

[返回 · 系统知识库](../README.md)

**本层 SSOT**：SYS→APP→MS→AC（SYS 唯一承接 PD）。下层不建实体文件。跨层回写不登记。企业标准只引用企业 application。方案 SSOT 只引用业务 application。

目录与阅读顺序见本页。

上一层入口：[../README.md](../README.md)。

## 章节

| 章节 | 文件 | 概述 |
|------|------|------|
| 系统概述 | [chapters/application-overview.md](chapters/application-overview.md) | 相对方案的使命、场景、范围、外部依赖差异。SYS 登记在系统范围 |
| 应用架构 | [chapters/application-architecture.md](chapters/application-architecture.md) | 应用与微服务。企业应用全景与参考架构说明上下文和分层，职责边界、能力矩阵、演进见方案 |
| 领域模型 | [chapters/application-domain-model.md](chapters/application-domain-model.md) | APP/MS 如何使用已登记的 BC、AGG |
| 服务设计 | [chapters/application-service-design.md](chapters/application-service-design.md) | 拆分、契约与 C4。MS 编号以应用架构为准 |
| 集成架构 | [chapters/application-integration.md](chapters/application-integration.md) | 本系统外部对接 |

架构决策不进 chapters。adr/ 尚无决策要点。

## 实体

| 链序 | 层级 | ID | 名称 | 文件/目录 |
|------|------|----|------|-----------|
| L2 | SYS | SYS-EXAMPLE | 订单系统 | [SYS-EXAMPLE/SYS-EXAMPLE.md](SYS-EXAMPLE/SYS-EXAMPLE.md) |
| L3 | SC | SC-EXAMPLE | 示例订单创建能力 | [SC/SC-EXAMPLE/SC-EXAMPLE.md](SC/SC-EXAMPLE/SC-EXAMPLE.md) |
| L3 | SC | SC-CANCEL | 订单取消能力 | [SC-CANCEL.md](SC/SC-CANCEL/SC-CANCEL.md) |
| L3 | APP | APP-EXAMPLE | 订单应用 | [SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md](SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md) |
| L4 | MS | APP-EXAMPLE/MS-EXAMPLE | 示例微服务 | [SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md](SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md) |
| L5 | AC | AC-EXAMPLE | 示例创建能力 | [APP-EXAMPLE/MS-EXAMPLE/AC-EXAMPLE.md](APP-EXAMPLE/MS-EXAMPLE/AC-EXAMPLE.md) |
| L5 | AC | AC-RELEASE | 请求释放预占库存 | [AC-RELEASE.md](APP-EXAMPLE/MS-EXAMPLE/AC-RELEASE.md) |
| L5 | AC | AC-CANCEL | 取消与退款申请 | [AC-CANCEL.md](APP-EXAMPLE/MS-EXAMPLE/AC-CANCEL.md) |
