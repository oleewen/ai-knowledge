---
type: Design Document
title: 企业知识库设计
version: 2026.12.10
---
# 企业知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，格式为 `yyyy.MM.dd`。版本由维护者人工发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

企业登记业务解决方案 BS，分配价值责任并维护标准。业务流程与软件实现由下游核实。

## 阅读顺序

1. [README.md](README.md) — 定位与导航  
2. 本文 — 契约、同步门禁、治理链  
3. [knowledge/README.md](knowledge/README.md) — 五视角  

入口：[README.md](README.md) · [INDEX-GUIDE.md](INDEX-GUIDE.md) · [knowledge-links.yaml](knowledge-links.yaml)

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 维护[五视角与证据](#五视角与证据)中的本层主定义，`overview/` 独立存放整理中的材料 |
| `domains/` | 域架构（`/sdx-domain-division`：只写 BD/各级 BSD 如何支撑 VC，不放方案正文）；**无** `solutions/` / `analysis/` / `features/` / `requirements/` |
| `adr/` | 企业层决策 + `CONTEXT.md` |
| `business-slots/business-{NAME}/` | 解决方案联邦槽位入口（软链）。企业不挂 `system-slots` |
| `knowledge-links.yaml` | 建联与同步编排（可空）；child 为解决方案；键为 `name` / `label`，不写层前缀 |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDX 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdx-与-knowledge_type)。

## 五视角与证据

按[四层设计](../DESIGN.md#2-四层五视角与知识载体)划分责任。表中主题不增加实体类型。不适用须写明依据，证据不足标待核实。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | VC、VS、BD、各级 BSD、EC、BU、BS、BI | 价值阶段、组织授权 | EC 分配与交接图 | 未建模 BU 时免组织实体，仍核实主责 |
| 产品 | 产品分类主题 | 业务库 PL | 分类下的产品线清单 | 无分类要求时免分类 |
| 应用 | 应用架构原则 | SYS、APP | 原则适用系统清单 | 无软件范围时免部署映射 |
| 数据 | 数据治理标准 | BO、DD | 标准覆盖的责任域 | 无受管数据时免映射 |
| 技术 | TC、准入与例外 | 技术服务型 PL | 供给与准入对照 | 无外采时免采购核对 |

用授权书、分配表和生效标准核实责任。已确认无人负责时列为分配缺口。

## 同步与门禁

正式建库前先确认企业库可用，逐项核实 BS、唯一主责组织、目标与边界、必要领域、核心 EC 分配、适用价值阶段与交接及有效企业标准。缺任一前提仅留候选。下级库只认相邻层的唯一治理父库，跨库协作不改变归属或写权限。

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

实现现状与企业主定义分别保真，偏离须显式决策；见 [按事实所有权处理冲突](../agent/modules/knowledge/ontology/model/contracts/governance.md#按事实所有权处理冲突)。

1. 下游 `business/` 整理可同步内容  
2. kb-link --check / --repair → 校验/修复 `business-slots/business-{NAME}` 软链
3. 校核 `knowledge/` 与 `knowledge-links.yaml`  
4. 内容更新遵循各仓 Git 工作流；溯源 `git log` / `git diff`

禁止实现细节入 company 正文；改目录语义先改**本元库模板**再 upgrade。全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。

## 治理引用

以下为现有治理和工具入口。与目标分层有差异时按[概要设计](../DESIGN.md#2-四层五视角与知识载体)走查，工具兼容性另验。

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 企业层](../agent/modules/knowledge/ontology/model/contracts/governance.md#企业层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.1 enterprise](../agent/modules/knowledge/instance/contracts/okf.md#101-enterprise) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（四层 · 5A）· [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [naming-conventions](../agent/modules/knowledge/instance/contracts/identity.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [adr-guidelines](../agent/modules/sdx/decision/contracts/adr.md) |
| 架构原则（MP/AP） | [architecture.md](../agent/modules/core/engineering/contracts/architecture.md) |
| 知识库原则（KP） | [principles.md](../agent/modules/knowledge/ontology/model/contracts/principles.md) |
