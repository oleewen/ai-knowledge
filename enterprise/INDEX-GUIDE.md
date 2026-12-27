---
type: Documentation
title: enterprise INDEX-GUIDE
---
# enterprise INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 企业知识库；候选文件 45 个，范围与边界见第七章。
>
> **定位**: 企业层目录驱动索引。只链接本层 `knowledge/**`。

## 一、概览

### 1.1 速查

- [knowledge/README.md](knowledge/README.md) — 五视角入口
- [knowledge/overview/README.md](knowledge/overview/README.md) — overview 缓冲入口

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 角色 | 企业知识库；企业架构与治理 |
| 首次定义 | VC / VS / BD / BSD / EC / BU / BS / BI / TC |
| 栈 | Markdown、YAML |
| 范围 | 本指南只链接本层 `knowledge/**` |
| 目录 | knowledge、domains、business-slots、adr、TODO |

## 二、目录结构

### 2.1 顶层职责

| 名称 | 职责 |
| --- | --- |
| 知识库 | 五视角实体与 overview 缓冲 |
| 领域架构 | 域总图与域设计 |
| 解决方案槽位 | 下级解决方案联邦入口 |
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
| 解决方案槽位 | 下级解决方案联邦入口 | 不把槽位当实体 |
| ADR | 企业决策记录 | 不写实现细节 |
| TODO | 未闭合事项 | 变更溯源用 Git |

## 三、知识视角

### 3.1 视角入口

| 视角 | 入口 | 本层实体 |
| --- | --- | --- |
| 业务 | [business/README.md](knowledge/business/README.md) | VC / VS / BD / BSD / EC / BU / BS / BI。由[企业战略](knowledge/business/chapters/enterprise-strategy.md)查[能力分配](knowledge/business/chapters/business-solution.md) |
| 产品 | [product/README.md](knowledge/product/README.md) | 战略、[分类](knowledge/product/chapters/product-classification.md)、[全景](knowledge/product/chapters/product-landscape.md)、度量与体验标准。仅引用业务 PL |
| 应用 | [application/README.md](knowledge/application/README.md) | [应用架构原则](knowledge/application/chapters/architecture-principles.md)、[适用范围](knowledge/application/chapters/application-landscape.md#原则适用范围)、参考架构、集成架构与架构治理，无本层实体 |
| 数据 | [data/README.md](knowledge/data/README.md) | 企业架构标准，无本层实体 |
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

### 实体索引

| id | 名称 |
| --- | --- |
| [BD-EXAMPLE](knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md) | 示例业务域 |
| [BI-ORDER](knowledge/business/BI/BI-ORDER.md) | 交易与履约共享的订单业务身份 |
| [BS-EXAMPLE](knowledge/business/BS/BS-EXAMPLE.md) | 交易 |
| [BS-FULFILLMENT](knowledge/business/BS/BS-FULFILLMENT.md) | 履约 |
| [BS-LOGISTICS](knowledge/business/BS/BS-LOGISTICS.md) | 物流 |
| [BS-TECH](knowledge/business/BS/BS-TECH.md) | 技术服务 |
| [BSD-EXAMPLE](knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md) | 示例一级业务子域 |
| [BSD-EXAMPLE-L2](knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE-L2.md) | 示例二级业务子域 |
| [BSD-EXAMPLE-L3](knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE-L3.md) | 示例三级业务子域 |
| [BU-EXAMPLE](knowledge/business/BU/BU-EXAMPLE.md) | 示例业务单元 |
| [EC-DELIVERY](knowledge/business/EC/EC-DELIVERY.md) | 组织订单交付 |
| [EC-EXAMPLE](knowledge/business/EC/EC-EXAMPLE.md) | 示例企业能力 |
| [EC-PLATFORM](knowledge/business/EC/EC-PLATFORM.md) | 传递交付通知 |
| [EC-SIGN](knowledge/business/EC/EC-SIGN.md) | 回传包裹签收 |
| [TC-EXAMPLE](knowledge/technical/TC/TC-EXAMPLE.md) | 主库数据库连接 |
| [TC-MESSAGE](knowledge/technical/TC/TC-MESSAGE.md) | 消息服务 |
| [TC-SUBSCRIBE](knowledge/technical/TC/TC-SUBSCRIBE.md) | 消息订阅 |
| [VC-EXAMPLE](knowledge/business/VC/VC-EXAMPLE.md) | 示例价值链 |
| [VS-CANCEL](knowledge/business/VS/VS-CANCEL.md) | 取消到退款 |
| [VS-PURCHASE](knowledge/business/VS/VS-PURCHASE.md) | 购买到收货 |
<!-- docs-build:entity-index:end -->

### 3.3 维护边界

实体 ID、字段与关系由 `knowledge/**` 维护；本指南只做导航，不复制正文。样例入口：

| 类型 | 样例 |
| --- | --- |
| 业务 | [VC-EXAMPLE.md](knowledge/business/VC/VC-EXAMPLE.md) · [BD-EXAMPLE.md](knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md) |
| 业务 | [BSD-EXAMPLE.md](knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md) |
| 能力 | [EC-EXAMPLE.md](knowledge/business/EC/EC-EXAMPLE.md) |
| 技术 | [消息服务](knowledge/technical/TC/TC-MESSAGE.md)、[TC-EXAMPLE.md](knowledge/technical/TC/TC-EXAMPLE.md) |

## 四、领域架构

| 项 | 说明 |
| --- | --- |
| 域总图 | 企业域架构总览 |
| 域设计 | 业务域与能力边界 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 五、解决方案槽位

| 项 | 说明 |
| --- | --- |
| 入口 | 解决方案联邦槽位 |
| 关系 | 下级解决方案通过清单和软链建联 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 六、ADR

| 项 | 说明 |
| --- | --- |
| 决策记录 | 企业层 ADR |
| 上下文 | 决策背景与约束 |
| 索引状态 | `[未索引]` 本指南只登记职责 |

## 七、索引边界

### 7.1 覆盖范围

`full + depth=2` 扫描企业知识库，候选文件 45 个。候选统计不等于全文精读；本指南只把已核实的目录、视角和样例入口写成导航事实。

### 7.2 排除列表

隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入。`knowledge` 外文档只登记职责，不写链接或路径字面量。

### 7.3 维护规则

目录、实体层级、领域架构、槽位或 ADR 变化后更新本指南；完成锚点只在正文和链接验证通过后写入。

<!-- sdx-indexing:indexing_finished_ms=1796472218009 -->
