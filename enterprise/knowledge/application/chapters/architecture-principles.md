---
type: Architecture Chapter
tags: [architecture, chapter]
title: 应用架构原则
---
<!-- markdownlint-disable-next-line MD025 -->
# 应用架构原则

[返回 · 应用架构](../README.md)

## 跨系统访问

订单创建示例采用条款 `AA-01`。跨系统写入应通过数据责任方公开的业务契约，禁止直接写入对方存储。系统内的分层依赖见[参考架构](reference-architecture.md#分层结构)。

从[应用全景](application-landscape.md#原则适用范围)按条款反查适用对象，再核对[集成边界](integration-architecture.md#集成边界)与[例外结果](architecture-governance.md#例外核对)。无软件承接范围且有依据时免部署映射。
