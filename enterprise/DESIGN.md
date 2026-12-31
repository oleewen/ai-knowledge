---
type: Design Document
title: 企业知识库设计
version: 2026.12.10
---
<!-- markdownlint-disable-next-line MD025 -->
# 企业知识库设计

> **目标设计 · 待验证，尚未生效。** 当前写入仍按已发布契约执行。文首版本保留原发布值。

在元仓库中，应用架构原则参见工程架构约定 `../agent/modules/core/engineering/contracts/architecture.md` 和本体建模原则 `../agent/modules/knowledge/ontology/model/contracts/principles.md`。

## 版本

版本号表示四层知识库的统一内容发布版本，新发布采用 `yyyy.MMdd.N`，当日流水从 1 递增，历史版本保留原值。四层 `DESIGN.md` 的 `version` 随内容版本同步维护；版本经常规 Git 提交与标签追溯，不设独立发布命令或发布点。

企业登记业务解决方案 BS，分配价值责任并维护标准。业务流程与软件实现由下游核实。

[库入口](README.md) · [五视角导航](knowledge/README.md) · [索引指南](INDEX-GUIDE.md)

## 五视角与证据

本层首次定义 **8 类**独立实体。其余标准、要求和分类按主题写入章节，引用上游时沿用完整身份。派生结果注明可见范围。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | VC、VS、BD、EC、BU、BS、BI | 价值阶段、组织授权 | EC 分配与交接图 | 未建模 BU 时免组织实体，仍核实主责 |
| 产品 | 产品分类主题 | 业务库 PL | 分类下的产品线清单 | 无分类要求时免分类 |
| 应用 | 应用架构原则 | SYS、APP | 原则适用系统清单 | 无软件范围时免部署映射 |
| 数据 | 数据治理标准 | BO、DD | 标准覆盖的责任域 | 无受管数据时免映射 |
| 技术 | TC、准入与例外 | 技术服务型 PL | 供给与准入对照 | 无外采时免采购核对 |

## 企业建库目标

企业为每个业务解决方案 BS 登记唯一标识、唯一主责组织、目标和服务边界，说明服务对象、业务范围、结果责任和交接起止点。正式业务库只有一个企业父库，每个 BS 最多建一个逻辑业务库。使命、结果责任、边界和演进周期均独立时才拆分。地域与渠道差异优先通过运作模式或业务身份表达。

建库时即执行已有适用标准。领域划分、能力分配、价值阶段交接和标准清单可以逐步补齐。核查分配时区分主责组织与实际承接组，分别保留服务对象、范围及职责限制。

**价值链 VC、价值流 VS。** VS 可独立存在，按需归入 VC。阶段 VSS 内嵌在 VS，使用稳定局部标识。通过 VS、VSS 和所需 EC 追溯领域，取消通用 BD → VC 直连。

**业务单元 BU、方案 BS。** 仅对独立经营单元建立 BU，其他组织用引用表达。BS 可声明多个授权 BD，按 EC 分配另算实际承担范围。BU 通过参与的 BS 追溯领域，独立授权写在章节。

**能力分配。** BS 对 EC 只分配主责或协同，记录组织、范围、服务对象与承接要求。同范围、同阶段、同一结果的主责唯一。取消指定消费和 EC 实际消费统计。DC 之间的使用不转移责任，也不推导对 EC 的支撑或消费。

**业务身份 BI、技术能力 TC。** 企业定义基础 BI 和公共身份维度字典。原始 BS 和当前 BS 为必填维度，发起时相同。原始 BS 保持稳定，当前 BS 限定可选 EI 的集成范围。各方案在业务身份章节声明专项策略，跨契约传递按授权映射。TC 只按企业规划、共享供给、标准或治理需要建立。

**领域与能力。** 企业定义多级业务域 BD，建议两级。业务库定义 BSD，每棵树的根引用本 BS 获授权的 BD 或其后代。系统库声明 BC 与 BSD 的映射。EC 组成无环分解树，可归属零或一个 BD。责任域已知时只向同域或后代域分解。明确未分配、缺少依据与归属冲突分别报告。

### 章节清单

现有 34 个主题按业务、产品、应用、数据、技术分别列出 9、5、5、7、8 项。按责任与变化边界选用、拆合，新装无需生成空章节。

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

## 本层契约

企业临时划分材料放在 `domains/`，定稿写回章节。通过 `business-slots/` 接入业务库。 跨库使用不改变主定义、父库或写权限。联邦关系由 [knowledge-links.yaml](knowledge-links.yaml) 记录。阶段目录、ADR 和槽位按需创建。

## 同步与门禁

1. 在 `knowledge/<视角>/chapters/` 的唯一主定义章节确认事实。可以直接改章，也可先把增量放入 `knowledge/overview/`。归档只结清本批已验收且原文唯一匹配的内容，变更前后由 Git 追溯。
2. 核对来源、授权与冲突。关系变化检查两端，改名涉及身份或宿主时核对所有有效引用。删除需单独授权。无法核实的范围保留待确认。
3. 正式分支接收验收后的变更。按同一提交生成实体、反向关系和索引，一实体一文件。草稿不参与正式查询，派生结果落后时回查同版章节。持续整改记入 [TODO-LIST.md](TODO-LIST.md)。

在元仓库中，应用架构原则参见工程架构约定 `../agent/modules/core/engineering/contracts/architecture.md` 和本体建模原则 `../agent/modules/knowledge/ontology/model/contracts/principles.md`。

## 版本

四层内容统一发布，目标格式为 `yyyy.MMdd.N`。首次切换前保留原版本，旧库按来源和完整提交核实。内容发布、模型契约与工具版本分别核对，日常知识变更不触发模板发布。
