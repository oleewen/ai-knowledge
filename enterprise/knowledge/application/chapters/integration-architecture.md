---
type: Architecture Chapter
tags: [architecture, chapter]
title: 集成架构
---
<!-- markdownlint-disable-next-line MD025 -->
# 集成架构

[返回 · 应用架构](../README.md)

## 集成边界

按[跨系统访问](architecture-principles.md#跨系统访问)核对调用方、接收方及写入责任。订单创建由授权调用方提交业务标识，订单系统校验并返回记录标识。超时后用同一业务标识重放，核对是否返回原记录且未重复创建。

对照系统能力条款和应用侧请求、写入及重放记录。只有首次成功的样本时，重放结果待核实。偏离访问约束时查[架构治理](architecture-governance.md#例外核对)。
