---
type: Design Document
title: 应用知识库设计
version: 2026.12.10
---
# 应用知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，格式为 `yyyy.MM.dd`。版本由维护者人工发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

一个应用库围绕一个 APP 核实实现。沿用系统定义的 APP、MS 和 AC，不在本层改写上游要求。

## 阅读顺序

1. [README.md](README.md) — 定位与 mode 路由  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角；字段见 [agent/modules/knowledge/instance/contracts/perspective-meta.md](../agent/modules/knowledge/instance/contracts/perspective-meta.md)  

入口：[README.md](README.md) · [INDEX-GUIDE.md](INDEX-GUIDE.md) · [knowledge-links.yaml](knowledge-links.yaml)

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 维护[五视角与证据](#五视角与证据)中的本层主定义，`overview/` 独立存放整理中的材料 |
| `analysis/` → `srs/` → `requirements/` | 应用 SDD；交付 ∈ `REQUIREMENT-{IDEA-ID}/` |
| `adr/` | 应用层 ADR + `CONTEXT.md` |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

贡献门禁：[knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（与本文分工：治理/贡献 vs 设计入口）。

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDD 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdd-与-knowledge_type)。无联邦槽位（槽位在 system）。

## 五视角与证据

按[四层设计](../DESIGN.md#2-四层五视角与知识载体)划分责任。表中主题不增加实体类型。不适用须写明依据，证据不足标待核实。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | DE、VO、DMS | BC、AGG、AB | 从代码定位行为实现 | 无领域服务时免 DMS |
| 产品 | 无独立类型，记录交互实现证据 | FT、UC、SR | 从入口反查受影响功能 | 纯技术处理可无业务 UC |
| 应用 | AS、API | APP、MS、AC | 按调用记录还原入口与主 AS | 内部 AS 可无直接 API |
| 数据 | TBL、PDS | ENT、AC 读写要求 | 由 AS 实际读写还原字段血缘 | 无持久化时免物理表 |
| 技术 | MW、CMP | APP、TC、平台服务条目 | 由运行配置汇总依赖 | 无中间件时免 MW |

按版本和环境核对代码、日志、表结构及配置。实测读写违反 AC 要求时，分别保留现状与要求，记录执行缺口。

## 同步与门禁

正式建库前核实[企业核对项](../enterprise/DESIGN.md#同步与门禁)、系统父库与 APP 身份。缺任一前提仅留候选。下级库只认相邻层的唯一治理父库，跨库协作不改变归属或写权限。

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. 本库维护文档树与实体 SSOT  
2. 系统侧 kb-link 建应用槽位；检查/修复见 kb-link（本库为下级仓）
3. 本库：`kn-extract` / `kn-archive` 写 `knowledge/overview/{NAME}-overview.md` 与视角 `chapters/`  
4. 上行：各仓 Git 更新 → 检查槽位 → distill（**仅**系统 overview）→ 系统 archive；distill **不**写本库 overview
5. 术语/目录/链接与 README、INDEX-GUIDE、index 一致；跨层无双份主定义  

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。改目录语义先改**本元库模板**再 upgrade。

## 治理引用

以下为现有治理和工具入口。与目标分层有差异时按[概要设计](../DESIGN.md#2-四层五视角与知识载体)走查，工具兼容性另验。

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 应用层](../agent/modules/knowledge/ontology/model/contracts/governance.md#应用层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.4 application](../agent/modules/knowledge/instance/contracts/okf.md#104-application) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（四层 · 5A）· [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [naming-conventions](../agent/modules/knowledge/instance/contracts/identity.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [adr-guidelines](../agent/modules/sdx/decision/contracts/adr.md) |
