---
type: Documentation Root
tags: [governance]
title: "应用知识库（顶层 `application/`）"
---
# 应用知识库（顶层 `application/`）

每个 APP 在源码仓维护一个逻辑应用库。`knowledge/` 按五视角组织 DE、VO、DMS、AS、API、TBL、PDS、MW、CMP。APP/MS 由系统层首次定义。无父库时先[预登记本地身份](README-s.md#无父库建档)，接入时核对[同名冲突与回退](README-c.md#接入走查)。

- 单仓多应用分别列出包含、排除与共享路径。例如订单库只跟踪 `orders/`，支付库只跟踪 `payments/`，两者另列 `shared/`。支付专属变更不推进订单基线，共享变更由两库分别核实。
- 多仓应用由主仓承载唯一知识正文。例如订单主仓关联履约仓的 `dispatch/`，逐仓记录仓库、源码范围、主干、已核实提交、符号、时间和未覆盖路径。关联仓不可读时标待核实，不能沿用主仓提交。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

初始化模式：`mode=s` → [README-s.md](README-s.md)；`mode=c` → [README-c.md](README-c.md)

按需：[adr/](adr/README.md) · [analysis/](analysis/README.md) · [srs/](srs/README.md) · [requirements/](requirements/README.md)；贡献门禁见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)

模板占位：`*-EXAMPLE`（最小演示链，可替换）。

规范：[okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [knowledge-layout](../agent/modules/knowledge/instance/contracts/storage.md)；语义 SSOT 经 [DESIGN.md](DESIGN.md) → [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)
