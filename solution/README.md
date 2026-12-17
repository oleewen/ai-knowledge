---
type: Documentation Root
tags: [governance]
title: "解决方案知识库（顶层 `solution/`）"
---
# 解决方案知识库（顶层 `solution/`）

解决方案层治理根：一条业务线对应一个 **SLN**（一仓一 SLN），明确业务架构、主流程、业务子域、产品架构（PL/PD）、数据主权与技术选型；不写系统、应用实现。契约见 [DESIGN.md](DESIGN.md)；语义见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

按需：`knowledge-links.yaml` · [system-slots/](system-slots/README.md) · [adr/](adr/README.md)

模板占位：`knowledge/overview/NAME-overview.md`（拷为 `{NAME}-overview.md`）、`*-EXAMPLE`（可替换）。

装机：`docs-install --type=solution`（别名 `sln`）。
