---
type: Documentation
title: enterprise INDEX-GUIDE
---
# enterprise INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 企业知识库；范围与边界见“索引边界”。
>
> **定位**: 企业层目录驱动索引。只链接本层 `knowledge/**`。

## 一、概览

### 1.1 速查

- [knowledge/README.md](knowledge/README.md) — 五视角入口
- [INDEX-GUIDE.md](INDEX-GUIDE.md) — 本目录地图

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 角色 | 企业知识库；企业架构与治理 |
| 首次定义 | VC / VS / BD / BSD / EC / BU / BS / BI / TC |
| 栈 | Markdown、YAML |
| 范围 | 本指南只链接本层 `knowledge/**` |

## 二、目录结构

### 2.1 顶层职责

| 目录/入口 | 职责 |
| --- | --- |
| 知识库 | 五视角实体与 overview 缓冲 |
| 领域架构 | 域总图与域设计 |
| 业务槽位 | 下级解决方案联邦入口 |
| ADR | 企业层决策与上下文 |
| 设计入口 | 本层契约与阅读顺序 |
| 待办 | 烤干未闭合事项 |

### 2.2 知识树

```text
knowledge/
├── README.md
├── business/ · product/ · application/ · data/ · technical/
└── overview/
```

### 2.3 层特有目录

| 名称 | 职责 | 边界 |
| --- | --- | --- |
| 领域架构 | 域总图与域设计 | 不写系统实现 |
| 业务槽位 | 下级解决方案联邦入口 | 不把槽位当实体 |
| ADR | 企业决策记录 | 不写实现细节 |
| TODO | 未闭合事项 | 变更溯源用 Git |

## 三、知识视角

### 3.1 视角入口

| 视角 | 入口 | 本层实体 |
| --- | --- | --- |
| 业务 | [business/README.md](knowledge/business/README.md) | VC / VS / BD / BSD / EC / BU / BS / BI |
| 产品 | [product/README.md](knowledge/product/README.md) | 无实体 |
| 应用 | [application/README.md](knowledge/application/README.md) | 上游引用 |
| 数据 | [data/README.md](knowledge/data/README.md) | 上游引用 |
| 技术 | [technical/README.md](knowledge/technical/README.md) | TC |
| overview | [overview/README.md](knowledge/overview/README.md) | extract / archive / tag |

### 3.2 实体导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/kn-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；指南地图骨架 ∈ `/kn-index`。

> 本层登记 **VC / VS / BD / BSD / EC / BU / BS / BI / TC**。

### 视角入口

- [知识库总说明](knowledge/README.md)
- [业务](knowledge/business/README.md)
- [产品](knowledge/product/README.md)
- [应用](knowledge/application/README.md)
- [数据](knowledge/data/README.md)
- [技术](knowledge/technical/README.md)
<!-- docs-build:entity-index:end -->

### 3.3 维护边界

实体 ID、字段与关系由 `knowledge/**` 维护；本指南只做导航，不复制正文。

## 四、领域架构

| 项 | 说明 |
| --- | --- |
| 域总图 | 企业域架构总览 |
| 域设计 | 业务域与能力边界 |
| 索引状态 | [未索引] |

## 五、业务槽位

| 项 | 说明 |
| --- | --- |
| 入口 | 解决方案联邦槽位 |
| 关系 | 下级解决方案通过清单和软链建联 |
| 索引状态 | [未索引] |

## 六、ADR

| 项 | 说明 |
| --- | --- |
| 决策记录 | 企业层 ADR |
| 上下文 | 决策背景与约束 |
| 索引状态 | [未索引] |

## 七、索引边界

### 7.1 覆盖范围

[未索引] 本轮目录扫描状态以实际 dry-run 结果为准。

### 7.2 排除列表

隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入。

### 7.3 维护规则

目录、实体层级、领域架构、槽位或 ADR 变化后更新本指南；完成锚点只在正文和链接验证通过后写入。

<!-- sdx-indexing:indexing_finished_ms=0 -->
