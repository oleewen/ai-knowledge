---
type: Agent Index Guide
title: solution INDEX-GUIDE
---
# solution INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 解决方案知识库；候选文件 44 个，范围与边界见第七章。
>
> **定位**: 解决方案层目录驱动索引。只链接本层 `knowledge/**`。

## 一、概览

### 1.1 速查

- [knowledge/README.md](knowledge/README.md) — 五视角入口
- [knowledge/overview/README.md](knowledge/overview/README.md) — overview 缓冲入口

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 角色 | 解决方案知识库；产品线与方案组合 |
| 首次定义 | SLN / PL / PD / BP / BSP / BSD-L2 / BS / MDG / TS |
| 栈 | Markdown、YAML |
| 范围 | 本指南只链接本层 `knowledge/**` |
| 目录 | knowledge、solutions、system-slots、adr、TODO |

## 二、目录结构

### 2.1 顶层职责

| 名称 | 职责 |
| --- | --- |
| 知识库 | 五视角实体与 overview 缓冲 |
| 解决方案 | 方案分析、组合与交付材料 |
| 系统槽位 | 下级系统联邦入口 |
| ADR | 解决方案决策与上下文 |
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
| 解决方案 | 方案分析与交付材料 | 不复制实体字段 |
| 系统槽位 | 下级系统联邦入口 | 不把槽位当实体 |
| ADR | 解决方案决策记录 | 不写实现细节 |
| TODO | 未闭合事项 | 变更溯源用 Git |

## 三、知识视角

### 3.1 视角入口

| 视角 | 入口 | 本层实体 |
| --- | --- | --- |
| 业务 | [business/README.md](knowledge/business/README.md) | BSD-L2 / BS |
| 产品 | [product/README.md](knowledge/product/README.md) | PL / PD / BP / BSP |
| 应用 | [application/README.md](knowledge/application/README.md) | SLN |
| 数据 | [data/README.md](knowledge/data/README.md) | MDG |
| 技术 | [technical/README.md](knowledge/technical/README.md) | TS |
| overview | [overview/README.md](knowledge/overview/README.md) | extract / archive / tag |

### 3.2 实体导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/docs-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；指南地图骨架 ∈ `/docs-indexing`。

> 本层登记 **SLN / PL / PD / BP / BSP / BSD-L2 / BS / MDG / TS**。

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
| [BP-EXAMPLE](knowledge/product/BP/BP-EXAMPLE.md) | 示例解决方案业务流程 |
| [BSD-EXAMPLE-L2](knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md) | 示例二级业务子域 |
| [BSP-EXAMPLE](knowledge/product/BP/BSP-EXAMPLE.md) | 示例业务子流程 |
| [MDG-EXAMPLE](knowledge/data/MDG-EXAMPLE.md) | 示例主数据域 |
| [PD-EXAMPLE](knowledge/product/PL-EXAMPLE/PD-EXAMPLE.md) | 示例产品服务 |
| [PL-EXAMPLE](knowledge/product/PL-EXAMPLE/PL-EXAMPLE.md) | 示例产品线 |
| [SLN-EXAMPLE](knowledge/application/SLN-EXAMPLE.md) | 示例解决方案 |
| [TS-EXAMPLE](knowledge/technical/TS/TS-EXAMPLE.md) | 示例技术服务 |
<!-- docs-build:entity-index:end -->

### 3.3 维护边界

实体 ID、字段与关系由 `knowledge/**` 维护；本指南只做导航，不复制正文。样例入口：

| 类型 | 样例 |
| --- | --- |
| SLN | [SLN-EXAMPLE.md](knowledge/application/SLN-EXAMPLE.md) |
| 业务 | [BSD-EXAMPLE-L2.md](knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md) |
| 产品 | [PL-EXAMPLE.md](knowledge/product/PL-EXAMPLE/PL-EXAMPLE.md) · [PD-EXAMPLE.md](knowledge/product/PL-EXAMPLE/PD-EXAMPLE.md) |
| 数据 | [MDG-EXAMPLE.md](knowledge/data/MDG-EXAMPLE.md) |
| 技术 | [TS-EXAMPLE.md](knowledge/technical/TS/TS-EXAMPLE.md) |

## 四、解决方案资产

| 项 | 说明 |
| --- | --- |
| 方案分析 | 目标、范围、职责边界与交付切分 |
| 方案组合 | 产品与系统组合关系 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 五、系统槽位

| 项 | 说明 |
| --- | --- |
| 入口 | 系统联邦槽位 |
| 关系 | 下级系统通过清单和软链建联 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 六、ADR

| 项 | 说明 |
| --- | --- |
| 决策记录 | 解决方案层 ADR |
| 上下文 | 决策背景与约束 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 七、索引边界

### 7.1 覆盖范围

`full + depth=2` 扫描解决方案知识库，候选文件 44 个。候选统计不等于全文精读；本指南只把已核实的目录、视角和样例入口写成导航事实。

### 7.2 排除列表

隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入。`knowledge` 外文档只登记职责，不写链接或路径字面量。

### 7.3 维护规则

目录、实体层级、方案材料、槽位或 ADR 变化后更新本指南；完成锚点只在正文和链接验证通过后写入。

<!-- sdx-indexing:indexing_finished_ms=1796472218009 -->
