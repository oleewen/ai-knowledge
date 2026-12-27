---
type: Architecture Chapter
tags: [architecture, chapter]
title: 数据模型
---
<!-- markdownlint-disable-next-line MD025 -->
# 数据模型

[返回 · 数据架构](../README.md)

## 物理模型

以下为创建场景的演示输入，DDL V1 仅定义样例。实际迁移文件、权限、保留期限和生产版本均未核实。

### 数据表

- 无存储。请求内校验结果随调用结束释放，无独立读写，不建 TBL 或 PDS。若落入关系表，即使称为快照也按 TBL 登记。
- 技术表。[重放进度](../ENT-EXAMPLE/TBL-REPLAY.md)只记录任务位置。目录用于归档，不能据此推导 ENT 归属或业务写权限。
- 跨表投影。以 ENT-EXAMPLE 为逻辑对象，在同一读快照中用[主表](../ENT-EXAMPLE/TBL-EXAMPLE.md)按 id 左连接[扩展表](../ENT-EXAMPLE/TBL-DETAIL.md)。biz_id 原值转为 bizId，缺失的 reason 输出 null。内连接会漏掉历史主记录。
- [查询快照](../ENT-EXAMPLE/PDS-SNAPSHOT.md)是非表结构。游标只覆盖新记录，旧行更新需按 id 失效并重建。缓存允许短时滞后，强一致查询直接读库。

AC-EXAMPLE 要求创建前检查业务标识并逻辑写入 ENT-EXAMPLE。[APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](../../application/APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) 只声明写主表。不能由逻辑映射推出它写扩展表、游标或缓存，也不能证明检查已执行。

## 模型版本

新增退款原因枚举时，从 reason 反查导入校验、联查投影、JSON 解码与查询展示。先让读端容忍旧记录缺字段和未知值，再放开写入。回滚先停新值写入，保留原值并失效受影响缓存。接口和消息订阅清单未核实，不能宣称全部兼容。

样例仅允许投影账号读两表、写快照，日志隐藏业务标识。上线前核对数据责任方批准的访问范围、留存和清理计划。
