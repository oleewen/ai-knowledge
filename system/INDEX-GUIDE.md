---
type: Documentation
title: system INDEX-GUIDE
---
# system INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 系统知识库；候选文件 68 个，范围与边界见第七章。
>
> **定位**: 系统层目录驱动索引。只链接本层 `knowledge/**`。

## 一、概览

### 1.1 速查

- [knowledge/README.md](knowledge/README.md) — 五视角入口
- [knowledge/overview/README.md](knowledge/overview/README.md) — overview 缓冲入口

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 角色 | 系统知识库；业务、产品、应用与数据知识 |
| 首次定义 | SYS / BSD-L3 / BC / AGG / AB / PM / FT / FR / UC / BR / APP / MS / DS / ENT |
| 栈 | Markdown、YAML |
| 范围 | 本指南只链接本层 `knowledge/**` |
| 目录 | knowledge、requirements、analysis、features、application-slots、adr、TODO |

## 二、目录结构

### 2.1 顶层职责

| 名称 | 职责 |
| --- | --- |
| 知识库 | 五视角实体与 overview 缓冲 |
| 需求 | SDD 需求、分析与特性材料 |
| 应用槽位 | 下级应用联邦入口 |
| ADR | 系统层决策与上下文 |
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
| 需求 | requirements / analysis / features | 不复制实体字段 |
| 应用槽位 | 下级应用联邦入口 | 不把槽位当实体 |
| ADR | 系统决策记录 | 不写实现细节 |
| TODO | 未闭合事项 | 变更溯源用 Git |

## 三、知识视角

### 3.1 视角入口

| 视角 | 入口 | 本层实体 |
| --- | --- | --- |
| 业务 | [business/README.md](knowledge/business/README.md) | BSD-L3 / BC / AGG / AB |
| 产品 | [product/README.md](knowledge/product/README.md) | PM / FT / FR / UC / BR |
| 应用 | [application/README.md](knowledge/application/README.md) | SYS / APP / MS |
| 数据 | [data/README.md](knowledge/data/README.md) | MDG / DS / ENT |
| 技术 | [technical/README.md](knowledge/technical/README.md) | 技术规范与章节 |
| overview | [overview/README.md](knowledge/overview/README.md) | extract / archive / tag |

### 3.2 实体导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/docs-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；指南地图骨架 ∈ `/docs-indexing`。

> 本层登记 **SYS / BSD-L3 / BC / AGG / AB / PM / FT / FR / UC / BR / APP / MS / DS / ENT**。

### 视角入口

- [知识库总说明](knowledge/README.md)
- [业务](knowledge/business/README.md)
- [产品](knowledge/product/README.md)
- [应用](knowledge/application/README.md)
- [数据](knowledge/data/README.md)
- [技术](knowledge/technical/README.md)

### 实体索引

| full_id | 名称 |
| --- | --- |
| [AB-EXAMPLE](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md) | 示例能力 |
| [AGG-EXAMPLE](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md) | 示例聚合 |
| [APP-EXAMPLE](knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md) | 示例应用 |
| [APP-EXAMPLE/MS-EXAMPLE](knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md) | 示例微服务 |
| [BC-EXAMPLE](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md) | 示例限界上下文 |
| [BR-EXAMPLE](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/BR-EXAMPLE.md) | 示例规则 |
| [BSD-EXAMPLE-L3](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BSD-EXAMPLE-L3.md) | 示例三级业务子域 |
| [DS-EXAMPLE](knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md) | 示例数据源 |
| [ENT-EXAMPLE](knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md) | 示例实体 |
| [FR-EXAMPLE](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/FR-EXAMPLE.md) | 示例功能需求 |
| [FT-EXAMPLE](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md) | 示例功能 |
| [PM-EXAMPLE](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md) | 示例产品模块 |
| [SYS-EXAMPLE](knowledge/application/SYS-EXAMPLE/SYS-EXAMPLE.md) | 示例系统 |
| [UC-EXAMPLE](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/UC-EXAMPLE.md) | 示例用例 |
<!-- docs-build:entity-index:end -->

### 3.3 维护边界

实体 ID、字段与关系由 `knowledge/**` 维护；本指南只做导航，不复制正文。样例入口：

| 类型 | 样例 |
| --- | --- |
| SYS | [SYS-EXAMPLE.md](knowledge/application/SYS-EXAMPLE/SYS-EXAMPLE.md) |
| APP | [APP-EXAMPLE.md](knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md) |
| MS | [MS-EXAMPLE.md](knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md) |
| 业务 | [BSD-EXAMPLE-L3.md](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BSD-EXAMPLE-L3.md) · [AGG-EXAMPLE.md](knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md) |
| 产品 | [PM-EXAMPLE.md](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md) · [FT-EXAMPLE.md](knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md) |
| 数据 | [DS-EXAMPLE.md](knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md) · [ENT-EXAMPLE.md](knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md) |

## 四、需求与设计

| 阶段 | 用途 | 索引状态 |
| --- | --- | --- |
| 需求 | 系统需求与验收材料 | [未索引] 仅在阶段目录维护 |
| 分析 | 目标、范围、影响与风险 | [未索引] 仅在阶段目录维护 |
| 特性 | 功能特性拆分 | [未索引] 仅在阶段目录维护 |

## 五、应用槽位

| 项 | 说明 |
| --- | --- |
| 入口 | 应用联邦槽位 |
| 关系 | 下级应用通过清单和软链建联 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 六、ADR

| 项 | 说明 |
| --- | --- |
| 决策记录 | 系统层 ADR |
| 上下文 | 决策背景与约束 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 七、索引边界

### 7.1 覆盖范围

`full + depth=2` 扫描系统知识库，候选文件 68 个。候选统计不等于全文精读；本指南只把已核实的目录、视角和样例入口写成导航事实。

### 7.2 排除列表

隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入。`knowledge` 外文档只登记职责，不写链接或路径字面量。

### 7.3 维护规则

目录、实体层级、阶段材料、槽位或 ADR 变化后更新本指南；完成锚点只在正文和链接验证通过后写入。

<!-- sdx-indexing:indexing_finished_ms=1796472218009 -->
