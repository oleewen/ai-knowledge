---
type: Design Document
title: 企业知识库设计
version: 2026.12.10
---
# 企业知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，新发布采用 `yyyy.MMdd.N`，当日流水从 1 递增，历史版本保留原值。维护者授权后由 `kb-publish` 发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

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

## 企业建库目标

以下为[正式契约变更对照](../DESIGN.md#正式契约变更对照)中的目标，切换前仍按现行契约核验。

**D01、D02 目录与身份。** 企业模板为全部九类各提供正文，生产库按适用性建设。业务视角按 VC、VS、BD、EC、BU、BS、BI 分目录。每个 BD 实例聚合自身及各级 BSD，所有 BSD 合计一类。EC 路径独立于 BD 和 VC。VSS 内嵌于 VS，以 VS 身份和稳定局部标识定位。技术视角单列 TC。

**D04、D05 责任域。** 每项 EC 唯一归属一个 BD 或任意层级 BSD。缺失、多重或无法解析的归属均不能通过。子 EC 仅在父能力责任域或其后代域分解。兄弟域通过使用或支撑协作。

**D06、D07 反查。** 从 VC 查 VS 和内嵌 VSS 的所需 EC，反向按实际依赖阶段追到 VS、VC，无需手填 EC 直连 VC。分配保留角色、服务范围、服务对象、组织和承接要求，取消重复的 `domain`。按 EC 责任域分别汇总 BS 的主责、协同和使用域，承担域为主责与协同的去重并集。未读阶段标待核实。

**D08、D09 正式建库。** EC 可先登记。按[同步与门禁](#同步与门禁)核实核心能力适用范围内的阶段和交接。不适用须有依据，留空待核实。相同 EC、相同服务范围且适用阶段相同时只能有一个主责，可有多个协同和使用方。仅在范围不足以区分时限定 VSS。单独核验 BS 唯一主责组织和每项分配。主责重叠报冲突，明确无人负责报缺口，证据不足待核实。三者均保留候选，不能把使用方提升为主责。

**D11、D12 产品全景。** 企业逐维定义分类、单选或多选约束和适用条件，业务库 PL 引用分类。能从现有关系推导的维度直接引用关系。按唯一所属 BS 汇总至 PL，跨方案复用不重复计数。有据的规划 PL 可列入，注明未覆盖库，不推造 PD。

**D13、D14、D15、D19 电商边界。** 按[电商四层验收样例](../DESIGN.md#电商四层验收样例)登记交易、履约、物流、技术服务四个平级 BS。公共平台由技术服务 BS 供给，交易仅引用。只展开交易方案、订单系统和订单应用。

### 章节清单

D03 业务 9 章、D10 产品 5 章、D16 应用 5 章、D17 数据 7 章、D18 技术 8 章，共 34 章。各视角 README 按下表确定阅读顺序。`chapters/` 内使用无数字序号的概念名和 Markdown 文件。章节解释并引用实体，`overview/` 保留待归档增量，按二级标题核对归档行与回链。战略、分类和治理记录不增加实体类型。

| 视角 | 标题 | 文件名 |
| --- | --- | --- |
| 业务 | 使命愿景 | `mission-and-vision.md` |
| 业务 | 企业战略 | `enterprise-strategy.md` |
| 业务 | 商业模式 | `business-model.md` |
| 业务 | 价值链与价值流 | `value-chain-and-stream.md` |
| 业务 | 业务域划分 | `business-domain-division.md` |
| 业务 | 企业能力 | `enterprise-capability.md` |
| 业务 | 组织与职责 | `organization-and-responsibility.md` |
| 业务 | 业务解决方案与能力分配 | `business-solution.md` |
| 业务 | 业务身份契约 | `business-identity.md` |
| 产品 | 产品战略 | `product-strategy.md` |
| 产品 | 产品分类 | `product-classification.md` |
| 产品 | 产品全景 | `product-landscape.md` |
| 产品 | 产品度量标准 | `product-metrics.md` |
| 产品 | 产品体验标准 | `product-experience.md` |
| 应用 | 应用架构原则 | `architecture-principles.md` |
| 应用 | 应用全景 | `application-landscape.md` |
| 应用 | 参考架构 | `reference-architecture.md` |
| 应用 | 集成架构 | `integration-architecture.md` |
| 应用 | 架构治理 | `architecture-governance.md` |
| 数据 | 数据架构原则 | `data-principles.md` |
| 数据 | 数据全景 | `data-landscape.md` |
| 数据 | 数据标准 | `data-standards.md` |
| 数据 | 数据治理 | `data-governance.md` |
| 数据 | 数据共享与交换 | `data-sharing.md` |
| 数据 | 数据安全与隐私 | `data-security-privacy.md` |
| 数据 | 数据仓库与数据湖 | `data-warehouse-lake.md` |
| 技术 | 技术架构原则 | `technology-principles.md` |
| 技术 | 技术能力全景 | `technology-capability.md` |
| 技术 | 技术治理 | `technology-governance.md` |
| 技术 | 基础设施 | `infrastructure.md` |
| 技术 | 研发工程 | `engineering-and-devops.md` |
| 技术 | 技术安全 | `security.md` |
| 技术 | 可观测性 | `observability.md` |
| 技术 | 高可用与容灾 | `availability-and-disaster-recovery.md` |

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
