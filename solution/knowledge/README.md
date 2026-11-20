---
type: Documentation
title: 解决方案知识库
---
# 解决方案知识库

解决方案层五视角入口。分型见 okf-spec。契约见 DESIGN.md · knowledge-governance。

| 视角 | 入口 | 本层首次定义 |
|------|------|----------------|
| 业务 | [business/](business/README.md) | BSD-L2、BS |
| 产品 | [product/](product/README.md) | PL、PD、BP、BSP |
| 应用 | [application/](application/README.md) | SLN |
| 数据 | [data/](data/README.md) | MDG |
| 技术 | [technical/](technical/README.md) | TS |
| overview 缓冲 | [overview/](overview/README.md) | `{NAME}-overview.md` |

导航：[index.md](index.md) · INDEX-GUIDE 第四章。上层只写纯 ID：VC / BD / BSD-L1 / CAP / BL / TPL。下层不建实体文件。跨层回写不登记（下层单侧指向上层；`PD.uses_to` SYS 除外）。
