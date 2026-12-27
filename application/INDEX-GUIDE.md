---
type: Documentation
title: application INDEX-GUIDE
---
# application INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 应用知识库；候选文件 36 个，范围与边界见第六章。
>
> **定位**: 应用层目录驱动索引。只链接本层 `knowledge/**`。

## 一、概览

### 1.1 速查

- [knowledge/README.md](knowledge/README.md) — 五视角入口
- [knowledge/overview/README.md](knowledge/overview/README.md) — overview 缓冲入口

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 角色 | 应用知识库；实现级实体与应用 SDX |
| 首次定义 | DE / VO / DMS / AS / API / TBL / PDS / MW / CMP |
| 栈 | Markdown、YAML |
| 范围 | 本指南只链接本层 `knowledge/**` |
| 目录 | knowledge、analysis、srs、requirements、adr、TODO |

## 二、目录结构

### 2.1 顶层职责

| 名称 | 职责 |
| --- | --- |
| 知识库 | 五视角实体与 overview 缓冲 |
| 需求 | SDX 需求、分析与需求材料 |
| ADR | 应用层决策与上下文 |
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
| 需求 | requirements → analysis → srs | 不复制实体字段 |
| ADR | 应用决策记录 | 不写实现细节 |
| TODO | 未闭合事项 | 变更溯源用 Git |

## 三、知识视角

### 3.1 视角入口

| 视角 | 入口 | 本层实体 |
| --- | --- | --- |
| 业务 | [business/README.md](knowledge/business/README.md) | DE / VO / DMS |
| 产品 | [product/README.md](knowledge/product/README.md) | 无本层实体 |
| 应用 | [application/README.md](knowledge/application/README.md) | AS / API |
| 数据 | [data/README.md](knowledge/data/README.md) | TBL / PDS |
| 技术 | [technical/README.md](knowledge/technical/README.md) | MW / CMP |
| overview | [overview/README.md](knowledge/overview/README.md) | extract / archive / tag |

### 3.2 实体导航

<!-- docs-build:entity-index:begin -->
> 本块由 `/kn-build` 写入；实体台账 ∈ 各视角 README；正文 ∈ per-entity `{ID}.md`；指南地图骨架 ∈ `/kn-index`。

> 本层登记 **DE / VO / DMS / AS / API / TBL / PDS / MW / CMP**。

### 视角入口

- [知识库总说明](knowledge/README.md)
- [业务](knowledge/business/README.md)
- [产品](knowledge/product/README.md)
- [应用](knowledge/application/README.md)
- [数据](knowledge/data/README.md)
- [技术](knowledge/technical/README.md)

### 实体索引

| id | 名称 |
| --- | --- |
| [APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) | 示例创建操作 |
| [APP-EXAMPLE/MS-EXAMPLE/AS-REFUND](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/AS-REFUND.md) | 核对退款申请 |
| [APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/AS-RELEASE.md) | 核对库存释放 |
| [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL.md) | 记录买家取消 |
| [APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md) | 示例 API：创建 |
| [APP-EXAMPLE/MS-EXAMPLE/API-CANCEL](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-CANCEL/API-CANCEL.md) | 买家取消订单入口 |
| [CMP-EXAMPLE](knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md) | 示例组件 |
| [MW-EXAMPLE](knowledge/technical/MW-EXAMPLE/MW-EXAMPLE.md) | 示例中间件绑定 |
| [TBL-EXAMPLE](knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md) | 示例数据表 |
| [DE-EXAMPLE](knowledge/business/DE/DE-EXAMPLE/DE-EXAMPLE.md) | 示例订单 |
| [DMS-LIMIT](knowledge/business/DMS/DMS-LIMIT/DMS-LIMIT.md) | 示例可退额度 |
| [DMS-REVIEW](knowledge/business/DMS/DMS-REVIEW/DMS-REVIEW.md) | 示例退款复核 |
| [VO-MONEY](knowledge/business/VO/VO-MONEY/VO-MONEY.md) | 示例金额 |
| [PDS-SNAPSHOT](knowledge/data/ENT-EXAMPLE/PDS-SNAPSHOT.md) | 示例查询快照 |
| [TBL-DETAIL](knowledge/data/ENT-EXAMPLE/TBL-DETAIL.md) | 示例扩展表 |
| [TBL-REPLAY](knowledge/data/ENT-EXAMPLE/TBL-REPLAY.md) | 示例重放进度表 |
| [MW-CACHE](knowledge/technical/MW-CACHE/MW-CACHE.md) | 示例缓存绑定 |
<!-- docs-build:entity-index:end -->

### 3.3 维护边界

实体 ID、字段与关系由 `knowledge/**` 维护；本指南只做导航，不复制正文。样例入口：

| 类型 | 样例 |
| --- | --- |
| DE | [DE-EXAMPLE.md](knowledge/business/DE/DE-EXAMPLE/DE-EXAMPLE.md) |
| VO | [VO-MONEY.md](knowledge/business/VO/VO-MONEY/VO-MONEY.md) |
| DMS | [DMS-LIMIT.md](knowledge/business/DMS/DMS-LIMIT/DMS-LIMIT.md) |
| AS | [AS-EXAMPLE.md](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE.md) |
| PDS | [PDS-SNAPSHOT.md](knowledge/data/ENT-EXAMPLE/PDS-SNAPSHOT.md) |
| API | [API-EXAMPLE.md](knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md) |
| TBL | [TBL-EXAMPLE.md](knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md) |
| MW | [MW-EXAMPLE.md](knowledge/technical/MW-EXAMPLE/MW-EXAMPLE.md) |
| CMP | [CMP-EXAMPLE.md](knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md) |

## 四、需求与设计

| 阶段 | 用途 | 索引状态 |
| --- | --- | --- |
| 需求 | 应用需求与验收材料 | [未索引] 仅在阶段目录维护，本指南不转写 |
| 分析 | 目标、范围、影响与风险 | [未索引] 仅在阶段目录维护 |
| 需求 | 功能需求拆分 | [未索引] 仅在阶段目录维护 |

## 五、ADR

| 项 | 说明 |
| --- | --- |
| 决策记录 | 应用层 ADR |
| 上下文 | 决策背景与约束 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 六、索引边界

### 6.1 覆盖范围

`full + depth=2` 扫描应用知识库，候选文件 36 个。候选统计不等于全文精读；本指南只把已核实的目录、视角和样例入口写成导航事实。

### 6.2 排除列表

隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入。`knowledge` 外文档只登记职责，不写链接或路径字面量。

### 6.3 维护规则

目录、实体层级、阶段材料或 ADR 变化后更新本指南；完成锚点只在正文和链接验证通过后写入。

<!-- sdx-indexing:indexing_finished_ms=1796472218009 -->
