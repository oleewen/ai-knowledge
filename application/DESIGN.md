---
type: Design Document
title: 应用知识库设计
version: 2026.12.10
---
# 应用知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，格式为 `yyyy.MM.dd`。版本由维护者人工发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

`application/`：承接一个可部署启动的 APP，维护 API、API 处理过程、物理表、中间件绑定与组件；实现级实体与应用 SDD。APP/MS 由系统层首次定义，本层不重复定义。本库 `{NAME}-overview.md` 供 extract / archive；上行 distill 的业务正文只写系统 overview，来源另存治理证据。本文件 = 层根人类入口（契约短表 + 引用）；语义 SSOT ∈ `agent/modules/knowledge/`。

## 阅读顺序

1. [README.md](README.md) — 定位与 mode 路由  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角；字段见 [agent/modules/knowledge/instance/contracts/perspective-meta.md](../agent/modules/knowledge/instance/contracts/perspective-meta.md)  

入口：[README.md](README.md) · [INDEX-GUIDE.md](INDEX-GUIDE.md) · [knowledge-links.yaml](knowledge-links.yaml)

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 五视角；本层首次实体 **API / TBL / MW / CMP**；`knowledge/overview/{NAME}-overview.md`；宿主目录可留，不建 reference 文件 |
| `analysis/` → `features/` → `requirements/` | 应用 SDD；交付 ∈ `REQUIREMENT-{IDEA-ID}/` |
| `adr/` | 应用层 ADR + `CONTEXT.md` |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

贡献门禁：[knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（与本文分工：治理/贡献 vs 设计入口）。

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDD 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdd-与-knowledge_type)。无联邦槽位（槽位在 system）。

## 同步与门禁

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. 本库维护文档树与实体 SSOT  
2. 系统侧 docs-link 建应用槽位；检查/修复见 docs-link（本库为下级仓）
3. 本库：`docs-extract` / `docs-archive` 写 `knowledge/overview/{NAME}-overview.md` 与视角 `chapters/`  
4. 上行：各仓 Git 更新 → 检查槽位 → distill（**仅**系统 overview）→ 系统 archive；distill **不**写本库 overview
5. 术语/目录/链接与 README、INDEX-GUIDE、index 一致；跨层无双份主定义  

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。改目录语义先改**本元库模板**再 upgrade。

## 治理引用

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 应用层](../agent/modules/knowledge/ontology/model/contracts/governance.md#应用层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.4 application](../agent/modules/knowledge/instance/contracts/okf.md#104-application) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（四层 · 5A）· [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [naming-conventions](../agent/modules/knowledge/instance/contracts/identity.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [adr-guidelines](../agent/modules/sdx/decision/contracts/adr.md) |
