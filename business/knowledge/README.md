---
type: Documentation
title: 业务知识库
---
# 业务知识库

业务层五视角入口。分型见 okf-spec。契约见 DESIGN.md · knowledge-governance。

| 视角 | 入口 | 本层首次定义 |
|------|------|----------------|
| 业务 | [business/](business/README.md) | DC、SCN、BP、ACT、RR、BO、BR、BE |
| 产品 | [product/](product/README.md) | PL |
| 应用 | [application/](application/README.md) | 上游引用 |
| 数据 | [data/](data/README.md) | 业务凭据与语义要求 |
| 技术 | [technical/](technical/README.md) | 上游引用 |
| overview 缓冲 | [overview/](overview/README.md) | `{NAME}-overview.md` |

导航见本层 INDEX-GUIDE 第三章「知识视角」。本模板未登记父库，上游实体使用纯 ID。上游类型包括 VC / VS / BD / BSD / EC / BU / BS / BI / TC。下游不重复建立上游实体文件。跨层回写不登记（下层单侧指向上层）。
