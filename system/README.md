---
type: Documentation Root
tags: [governance]
title: "系统知识库（顶层 `system/`）"
---
# 系统知识库（顶层 `system/`）

系统层治理根：一个产品对应一个 **SYS**。系统层明确系统覆盖的三级业务子域、产品模块、限界上下文、聚合根、应用、微服务、功能特性、功能需求、用例、业务规则、数据源与数据实体。契约与门禁见 [DESIGN.md](DESIGN.md)；语义见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)。parent 是业务；键为 `name` / `label`，不写层前缀。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

按需：`knowledge.yaml` · [application-slots/](application-slots/README.md)（历史槽位只读） · [analysis/](analysis/README.md) · [srs/](srs/README.md) · [requirements/](requirements/README.md) · [adr/](adr/README.md)

模板占位：`knowledge/overview/NAME-overview.md`、`*-EXAMPLE`（可替换）。库关系：`kb-link` 预览、校验与按授权维护 `knowledge.yaml` 关系，不建软链或同步状态；内容更新及溯源用各仓 Git 工作流。

五视角的字段与例外见[视角契约](../agent/modules/knowledge/instance/contracts/perspective-meta.md)。
