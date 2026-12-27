---
type: Architecture Chapter
tags: [architecture, chapter]
title: 数据架构原则
---
<!-- markdownlint-disable-next-line MD025 -->
# 数据架构原则

[返回 · 数据架构](../README.md)

## 设计原则

企业维护生效标准。业务库用 BO 说明对象语义、业务主责和授权。系统库用 DD 声明管理边界，由 ENT 记录属性组的权威来源、写入方与消费方。维护 DD 的知识库、实际写入者与业务主责分别核实。

## 生命周期

从采集、共享到归档与销毁，逐段核对责任人、保留依据和到期处置。非功能约束按适用范围核实，例外记录批准人、适用对象与有效期，副本也要核对。
