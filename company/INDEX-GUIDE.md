---
type: Documentation
title: company INDEX-GUIDE
---
# company INDEX-GUIDE

> **最后更新**: 2026-11-20
> **定位**: 公司层九章索引指南。只引用本层 `knowledge/`。

## 一、项目概览

### 1.1 速查

* [knowledge/README.md](knowledge/README.md) — 五视角入口

### 1.2 元信息

* **角色**: 公司知识库。本层 ID 为 VC、BD、BL、BSD（`level: 1`）、CAP、TPL。产品视角无实体。见 [knowledge/README.md](knowledge/README.md)。
* **栈**: Markdown、YAML
* **范围**: 本指南只引用 `knowledge/`

`[未索引]` 层根说明、契约、建联清单不在 knowledge，本指南不引用。

## 二、架构视图

### 2.1 模块结构

```text
knowledge/
├── README.md / index.md
├── business/ · product/ · application/ · data/ · technical/
└── overview/
```

### 2.2 依赖关系

五视角入口见 [knowledge/README.md](knowledge/README.md)。

### 2.3 包结构

`[未索引]` 不在 knowledge，本指南不引用。

### 2.4 文档目录

文档目录就是上一节的 `knowledge/` 树。

## 三、接口清单

`[未索引]` 不在 knowledge，本指南不引用。

## 四、领域模型

### 4.1 业务术语

`[未索引]` 不在本层 knowledge，本指南不引用。

### 4.2 聚合根（知识组织）

| 聚合 | 职责 | 关键落点 |
|------|------|----------|
| 公司级实体 | VC / BD / BSD-L1 / CAP / BL / TPL | [knowledge/](knowledge/README.md) |
| overview 缓冲 | distill / extract / archive / tag | [knowledge/overview/](knowledge/overview/README.md) |
| 样例 | VC、BD、BSD、BL、CAP、TPL | [VC-EXAMPLE](knowledge/business/VC-EXAMPLE/VC-EXAMPLE.md) · [BD-EXAMPLE](knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md) · [BSD-EXAMPLE](knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md) · [BL-EXAMPLE](knowledge/business/BL/BL-EXAMPLE.md) · [CAP-EXAMPLE](knowledge/business/VC-EXAMPLE/CAP/CAP-EXAMPLE.md) · [TPL-EXAMPLE](knowledge/technical/TPL/TPL-EXAMPLE.md) |

`[未索引]` 域架构与联邦槽位不在 knowledge，本指南不引用。

### 4.3 领域服务

`[未索引]` 不在 knowledge，本指南不引用。

### 4.4 领域事件

`[未索引]` 不在 knowledge，本指南不引用。

### 4.5 视角导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/docs-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；九章骨架 ∈ `/docs-indexing`。

> 本层登记 **VC / BD / BSD-L1 / CAP / BL / TPL**。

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

公司实体正文在 `knowledge/`。入口 [overview/README.md](knowledge/overview/README.md)。

### 6.2 实体映射

`[未索引]` 字段表不在本指南展开。样例见 §4.2。

### 6.3 关系映射

关系见各实体正文。总入口 [knowledge/README.md](knowledge/README.md)。

### 6.4 SQL 索引

`[未索引]` 不在 knowledge，本指南不引用。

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

<!-- sdx-indexing:indexing_finished_ms=1791428119711 -->
