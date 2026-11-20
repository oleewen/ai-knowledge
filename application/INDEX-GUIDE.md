---
type: Documentation
title: application INDEX-GUIDE
---
# application INDEX-GUIDE

> **最后更新**: 2026-11-20
> **定位**: 应用层九章索引指南。只引用本层 `knowledge/`。

## 一、项目概览

### 1.1 速查

* [knowledge/README.md](knowledge/README.md) — 五视角入口

### 1.2 元信息

* **角色**: 应用知识库。本层首次定义 API、TBL、MW、CMP。见 [knowledge/README.md](knowledge/README.md)。
* **栈**: Markdown、YAML
* **范围**: 本指南只引用 `knowledge/`

| 视角 | 落点 | 本层实体 |
|------|------|----------|
| 业务 | [business/README.md](knowledge/business/README.md) | 无本层实体 |
| 产品 | [product/README.md](knowledge/product/README.md) | 无本层实体 |
| 应用 | [application/README.md](knowledge/application/README.md) | API |
| 数据 | [data/README.md](knowledge/data/README.md) | TBL |
| 技术 | [technical/README.md](knowledge/technical/README.md) | MW / CMP |

`[未索引]` 层根说明与装机模式文档不在 knowledge，本指南不引用。

## 二、架构视图

### 2.1 模块结构

```text
knowledge/
├── README.md / index.md
├── business/ · product/ · application/ · data/ · technical/
└── overview/
```

### 2.2 依赖关系

上游引用规则见 [knowledge/README.md](knowledge/README.md)。overview 用于 extract、archive、tag，不是 distill 目标。见 [overview/README.md](knowledge/overview/README.md)。

### 2.3 包结构

`[未索引]` 不在 knowledge，本指南不引用。

### 2.4 文档目录

文档目录就是上一节的 `knowledge/` 树。

## 三、接口清单

接口形状在 API 实体。样例 [API-EXAMPLE](knowledge/application/MS-EXAMPLE/API-EXAMPLE.md)。

### 3.1 服务接口

`[未索引]` 无运行时服务签名。形状见 API 样例。

### 3.2 HTTP 接口

`[未索引]` 不在 knowledge，本指南不引用。

### 3.3 定时任务

`[未索引]` 不在 knowledge，本指南不引用。

### 3.4 消息队列

`[未索引]` 不在 knowledge，本指南不引用。

## 四、领域模型

### 4.1 业务术语

`[未索引]` 不在本层 knowledge，本指南不引用。

### 4.2 聚合根（知识组织）

| 聚合 | 职责 | 关键落点 |
|------|------|----------|
| 本层首次实体 | API / TBL / MW / CMP | [knowledge/](knowledge/README.md) |
| 上游引用 | 不重复字段语义 | [上游引用](knowledge/README.md#上游引用) |
| 样例 | API、TBL、MW、CMP | [API-EXAMPLE](knowledge/application/MS-EXAMPLE/API-EXAMPLE.md) · [TBL-EXAMPLE](knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md) · [MW-EXAMPLE](knowledge/technical/MW-EXAMPLE/MW-EXAMPLE.md) · [CMP-EXAMPLE](knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md) |

`[未索引]` 阶段产物不在 knowledge，本指南不引用。

### 4.3 领域服务

`[未索引]` 不在 knowledge，本指南不引用。

### 4.4 领域事件

`[未索引]` 不在 knowledge，本指南不引用。

### 4.5 视角导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/docs-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；九章骨架 ∈ `/docs-indexing`。

> 本层仅登记 **API / TBL / MW / CMP**。

### 视角入口

- [知识库总说明](knowledge/README.md)
- [目录索引](knowledge/index.md)
- [业务](knowledge/business/README.md)
- [产品](knowledge/product/README.md)
- [应用](knowledge/application/README.md)
- [数据](knowledge/data/README.md)
- [技术](knowledge/technical/README.md)
<!-- docs-build:entity-index:end -->

## 五、业务逻辑

`[未索引]` 不在 knowledge，本指南不引用。样例实体见 §4.2。

## 六、数据映射

### 6.1 数据源

应用实体正文在 `knowledge/`。TBL 样例 [TBL-EXAMPLE](knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md)。

### 6.2 实体映射

`[未索引]` 字段表不在本指南展开。样例见 §4.2。

### 6.3 关系映射

关系见各实体正文。上游引用见 [knowledge/README.md](knowledge/README.md)。

### 6.4 SQL 索引

`[未索引]` 不在 knowledge，本指南不引用。字段形状见 [TBL-EXAMPLE](knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md)。

## 七、配置中心

`[未索引]` 不在 knowledge，本指南不引用。

## 八、索引边界

本指南只引用 `knowledge/`。knowledge 外文档可以读取，不写链接、路径或转写。本次只收引用边界，未重跑全量扫描，不更新完成锚点。

## 九、扩展资源

### 9.1 核心文档

入口见 [knowledge/README.md](knowledge/README.md)。

### 9.2 相关项目

`[未索引]` 不在 knowledge，本指南不引用。

### 9.3 工具链

| 用途 | 入口 |
|------|------|
| 九章地图 | `/docs-indexing` |
| 第四章实体块 | `/docs-build` |
| 目录索引与可视化 | `/docs-okf` |

技能文件不在 `knowledge/`，这里只写入口名。

<!-- sdx-indexing:indexing_finished_ms=1791431236005 -->
