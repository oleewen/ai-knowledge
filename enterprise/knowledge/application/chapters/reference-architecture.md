---
type: Architecture Chapter
tags: [architecture, chapter]
title: 参考架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 参考架构

[返回 · 应用架构](../README.md)

## 分层结构

订单创建中，接入层验证调用身份并转换请求，应用层协调事务，领域层判断业务条件，基础设施层通过端口提供持久化。接入层不得绕过业务校验直接落库，领域层不依赖具体存储实现。

分层描述依赖方向，与产品和业务域划分正交。涉及其他系统时按[集成边界](integration-architecture.md#集成边界)核对。
