---
type: Documentation
title: 业务知识库
---
# 业务知识库

业务层五视角入口。分型见 okf-spec。契约见 DESIGN.md · knowledge-governance。

| 视角 | 入口 | 本层首次定义 |
|------|------|----------------|
| 业务 | [business/](business/README.md) | BSD-L2、DC、SCN、BP、ACT、RR、BO、BR、BE |
| 产品 | [product/](product/README.md) | PD |
| 应用 | [application/](application/README.md) | 上游引用 |
| 数据 | [data/](data/README.md) | 业务凭据与语义要求 |
| 技术 | [technical/](technical/README.md) | 上游引用 |
| overview 缓冲 | [overview/](overview/README.md) | `{NAME}-overview.md` |

导航：本页 · INDEX-GUIDE 第四章。上层只写纯 ID：VC / VS / BD / BSD-L1 / EC / BU / BS / BI / TC。下层不建实体文件。跨层回写不登记（下层单侧指向上层；`PD.uses_to` SYS 除外）。
