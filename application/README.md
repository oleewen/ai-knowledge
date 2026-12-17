---
type: Documentation Root
tags: [governance]
title: "应用知识库（顶层 `application/`）"
---
# 应用知识库（顶层 `application/`）

应用层治理与导航根：承接一个可部署启动的 **APP**，维护其微服务 API、API 处理过程、物理表、中间件绑定与组件。`knowledge/` = 实现级实体 SSOT（API/TBL/MW/CMP）+ 五视角映射；APP/MS 由系统层首次定义；SDD = `analysis/` → `features/` → `requirements/`。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

初始化模式：`mode=s` → [README-s.md](README-s.md)；`mode=c` → [README-c.md](README-c.md)

按需：[adr/](adr/README.md) · [analysis/](analysis/README.md) · [features/](features/README.md) · [requirements/](requirements/README.md)；贡献门禁见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)

模板占位：`*-EXAMPLE`（最小演示链，可替换）。

规范：[okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [knowledge-layout](../agent/modules/knowledge/instance/contracts/storage.md)；语义 SSOT 经 [DESIGN.md](DESIGN.md) → [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)
