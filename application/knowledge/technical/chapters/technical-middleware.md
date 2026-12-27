---
type: Architecture Chapter
tags: [architecture, chapter]
title: 中间件与基础组件
---
<!-- markdownlint-disable-next-line MD025 -->
# 中间件与基础组件

[返回 · 技术架构](../README.md)

## 要求与配置

以下是演示输入。要求由样例给定，配置取自绑定记录。未取得生效配置、部署清单或运行样本，生产符合性未核实。

| 检查项 | 样例要求 | 测试配置 | 判断与复验 |
| --- | --- | --- | --- |
| [主库](../MW-EXAMPLE/MW-EXAMPLE.md)超时 | 最多 1000 毫秒 | 800 毫秒 | 静态值符合。注入慢请求验证超时与事务结果 |
| [缓存](../MW-CACHE/MW-CACHE.md)寿命 | 最多 300 秒 | 600 秒 | 偏差 300 秒。调低后核对新键和存量键的剩余时间 |

## 故障反查

从绑定的 implemented_by 找到[内部组件](../MW-EXAMPLE/CMP-EXAMPLE.md)，再区分方法和调用条件。以下调用关系为样例设定，操作与入口仅覆盖创建一条路径。

- 主库断连 → save → [APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](../../application/APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) → [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE](../../application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md) → UC-EXAMPLE → FT-EXAMPLE。创建能力 AC-EXAMPLE 受影响。按请求号关联连接错误与提交记录，未确认前不能报告创建成功。
- 缓存断连 → load 和[查询快照](../../data/ENT-EXAMPLE/PDS-SNAPSHOT.md)刷新受影响。观察回源流量与游标积压，恢复后限速重放。save 未走缓存，不能仅凭组件共享判定创建失败。回源压垮主库的间接影响须另查负载。

## 消息队列

写集群划分、主题/队列命名、保留策略与事件流对齐。

## 缓存

按上表检查 TTL。批量失效时限制并发回源，核对主库容量。

## 搜索引擎

写集群角色、索引生命周期、分片副本与安全隔离。

## 配置注册

示例工程约束为构建时锁定组件版本，启动时校验超时与 TTL 单位，凭据由部署环境注入，日志只记请求号和错误码。灰度时比对生效值和连接错误率，异常则回退到上一已验证版本及配套配置。真实构建命令、启动参数、告警阈值和其他直连调用方未核实。

## 任务调度

写批处理/定时平台、幂等、重试与告警。

## 对象存储

写桶命名、生命周期、预签名 URL 与权限策略。
