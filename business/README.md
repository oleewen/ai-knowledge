---
type: Documentation Root
tags: [governance]
title: "业务知识库（顶层 `business/`）"
---
# 业务知识库（顶层 `business/`）

业务层治理根：一个业务解决方案 **BS** 最多对应一个逻辑业务库，明确业务架构、场景、流程、职责、对象、规则、事件、产品与数字化要求；不首次定义系统、应用实现。契约见 [DESIGN.md](DESIGN.md)；语义见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

按需：`knowledge.yaml` · [system-slots/](system-slots/README.md)（历史槽位只读） · [adr/](adr/README.md)

模板占位：`knowledge/overview/NAME-overview.md`（拷为 `{NAME}-overview.md`）、`*-EXAMPLE`（可替换）。

初始化：`kb-init --layer business`；库关系由 `/kb-link` 维护。
