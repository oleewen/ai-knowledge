---
type: Documentation
title: application（mode=s · standalone）
---
# application（mode=s · standalone）

独立安装：本树同时承载 **knowledge SSOT** 与完整 **SDX**。共享入口 [README.md](README.md)；安装差异见[快速开始的选型说明](../quick-start.md#选型)。

## 无父库建档

先按[身份规则](../agent/modules/knowledge/instance/contracts/identity.md#身份范围与限定引用)预登记 APP 和 MS，再从核心入口追到操作和依赖。例如订单单体只有一个进程，也要登记 `APP-ORDER/MS-ORDER`，再用 `APP-ORDER/MS-ORDER/API-001` 定位入口。只有 `APP-ORDER/API-001` 时缺少服务归属，停止该入口归档。业务 BC 尚不可查时标待核对，不能按技术服务豁免。

## SDX 文档流

```text
knowledge（实体 SSOT；本层首次：DE / VO / DMS / AS / API / TBL / PDS / MW / CMP）
    │ 本库：kn-extract / kn-archive → knowledge/overview/{NAME}-overview.md
    │ 上行：kb-link 挂载 → system 槽位 → kn-distill → system overview
    │       （distill 不写本库 overview）
    │
analysis ──→ srs ──→ requirements
    └──────────────┴──────────────┴──→ 规约：{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/
```

**落地顺序**：补 knowledge ID → 写 analysis / srs → 建 requirements（`IDEA-ID` 对齐）。

## 阶段目录

| 阶段 | 目录 | 主要产物 |
|------|------|----------|
| 知识基线 | [knowledge](knowledge/README.md) | 五视角实体；治理 [agent/modules/knowledge](../agent/modules/knowledge/README.md) |
| 分析 | [analysis](analysis/README.md) | `ANALYSIS-{IDEA-ID}.md` |
| 需求 | [srs](srs/README.md) | `SRS-{IDEA-ID}.md` |
| 交付 | [requirements](requirements/README.md) | `REQUIREMENT-{IDEA-ID}/MVP-*` |

