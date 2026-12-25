# 知识库布局契约（Agent SSOT）

> **职责**：四层文档根、实体物理路径、索引落点与阶段目录。
> **边界**：实体归属见 [modules/knowledge/ontology/model/contracts/governance.md](../../ontology/model/contracts/governance.md)；字段见五视角 meta；文件格式见 [modules/knowledge/instance/contracts/okf.md](okf.md)；联邦清单见 [modules/knowledge/federation/contracts/federation.md](../../federation/contracts/federation.md)；overview 表结构见 [modules/knowledge/instance/contracts/overview.md](overview.md)。

**最后更新**: 2026-12-07

## 四层文档根

四层知识均落 `{DOC_DIR}/knowledge/`。下表使用元库目录名；消费库以 `.docsconfig` 的 DOC_DIR 为文档根。

| 层 | 人类入口 | 联邦槽位 |
| --- | --- | --- |
| 企业 enterprise | [README](../../../../../enterprise/README.md) · [DESIGN](../../../../../enterprise/DESIGN.md) | `enterprise/business-slots/business-{NAME}/` |
| 业务 business | [README](../../../../../business/README.md) · [DESIGN](../../../../../business/DESIGN.md) | `business/system-slots/system-{NAME}/` |
| 系统 system | [README](../../../../../system/README.md) · [DESIGN](../../../../../system/DESIGN.md) | `system/application-slots/application-{NAME}/` |
| 应用 application | [README](../../../../../application/README.md) · [DESIGN](../../../../../application/DESIGN.md) | 无 |

层职责、对象首次定义与 parent 基数以[治理规则](../../ontology/model/contracts/governance.md#四层职责边界)为准；本表只定义文档根、槽位与物理落点。槽位不能成为业务 knowledge 的链接目标，见[引用规范](../../federation/contracts/federation.md)。

## 文件与目录落点

### 通用落点

| 对象 | 路径 / 规则 |
| --- | --- |
| 层根契约 | `{DOC_DIR}/DESIGN.md` |
| 知识树入口 | `{DOC_DIR}/knowledge/README.md` |
| 视角实体 | `knowledge/{business,product,application,data,technical}/…/{ID}.md`；文件名保留局部 ID，台账按完整身份定位 |
| 字段定义 | `agent/modules/knowledge/instance/contracts/perspective-meta.md` 各 `## {视角}` 节；应用注册等可使用 `{id}.yaml`，实体正文仍遵 OKF |
| 目录入口 | `knowledge/README.md` 及各视角/子目录 README；不再要求或维护 `index.md` |
| 实体台账 | 各视角 README；视角导航在 INDEX-GUIDE.md 实体导航，由 kn-build 维护 |
| 阶段说明 | 各阶段目录 README |
| ADR | 四层各自 `adr/`；命名与台账见 [modules/sdx/decision/contracts/adr.md](../../../sdx/decision/contracts/adr.md) |

**实体目录父级**：从正文关系段先取同层 `parent`，没有则取同层 `implements_to`；frontmatter 不另写路径父级。跨层关系仅在下表明确的宿主场景提供已核实宿主 ID，不沿跨层父链普遍推导本层路径。有子概念的父实体与子实体尽量在父层目录可见。上层 ID 可以作宿主目录或普通导航，不能复制上层实体。

### 各层路径差额

下表相对各层 `knowledge/`；仅定义物理落点，不重复实体归属与关系语义。

| 层 / 视角 | 路径差额 |
| --- | --- |
| 企业 / 业务 | `business/{VC-ID}/{VC-ID}.md`；`business/BD/{BD-ID}/{BD-ID}.md`；BSD 各级：`business/BD/{BD-ID}/{BSD-ID}.md`；`business/{BD或VC宿主}/EC/{id}.md`；`business/BS/{id}.md`；`business/BU/{id}.md`；`business/VS/{id}/{id}.md`；`business/BI/{id}/{id}.md` |
| 企业 / 技术 | `technical/TC/{id}.md` |
| 业务 / 业务 | `business/{DC、SCN、ACT、BR、BE}/{id}/{id}.md`；`business/BO/{id}/{id}.md`；`business/BP/{id}/{id}.md` |
| 业务 / 业务 | `business/RR/{id}.md`。BP 内嵌 ST 步骤，不生成 BSP 实体文件 |
| 业务 / 产品 | `product/PL/{id}/{id}.md` |
| 业务 / 数据 | 数据凭据/语义在 business 的视角主题；DD 下沉系统层 `data/DD/{id}/{id}.md` |
| 业务 / 技术 | 不再有独立技术实体；`TC` 只在企业层定义，技术服务型 PL 归业务层 |
| 系统 / 业务 | BC/AGG/AB 采用已核实宿主链：`business/{宿主…}/{BC|AGG|AB-ID}/{ID}.md`（宿主段数按类型登记） |
| 系统 / 产品 | `product/{PD宿主}/{PM-ID}/{PM-ID}.md`；`product/{PD、FT、UC、SR}/{ID}/{ID}.md` |
| 系统 / 应用 | `application/{SYS-ID}/{SYS-ID}.md`；`application/SC/{SC-ID}/{SC-ID}.md`；`application/{SYS-ID}/{APP-ID}/{APP-ID}.md`；`application/{SYS-ID}/{APP-ID}/{MS-ID}/{MS-ID}.md` |
| 系统 / 数据 | `data/DD/{DD-ID}/{DD-ID}.md`；`data/{DD宿主}/{DS-ID}/{DS-ID}.md`；`data/{DD宿主}/[DS-ID/]{ENT-ID}.md` |
| 系统 / 技术 | 无独立 TC/TPL 实体；系统引用企业层 TC 与技术服务型 PL |
| 应用 / 业务 | `business/{DE\|VO\|DMS}/{id}/{id}.md` |
| 系统 / 应用能力 | `application/{APP-ID}/{MS-ID}/{AC-ID}.md` |
| 应用 / 服务 | `application/{APP-ID}/{MS-ID}/{AS-ID}.md` |
| 应用 / 接口 | `application/{APP-ID}/{MS-ID}/{API-ID}/{API-ID}.md`（须有已核实 APP/MS 宿主链） |
| 应用 / 数据 | `data/{ENT-ID}/{TBL-ID}.md`；`data/{ENT-ID}/{PDS-ID}.md` |
| 应用 / 技术 | `technical/{MW-ID}/{MW-ID}.md`；`technical/{MW-ID}/{CMP-ID}.md` |

仅 BSD 是带 `levels` 的抽象类：BSD-L1 和 BSD-L2 均属企业层，层级由 `hierarchy` 标明。BO 仅在业务层定义，TC 仅在企业层定义；二者可在本层内多级分解，但不以跨库层 `levels` 表示。

未单列的实体遵通用落点及现有层模板；ID 字面规则见 [modules/knowledge/instance/contracts/identity.md](identity.md)。

身份与物理路径分开：限定身份不是 href，目录名不能替代归属证据；完整身份到已有文件须核对台账。共享解析器已支持限定身份与现行 AS 和 API 落点；新建须传已核实的 APP/MS 宿主链，不能把完整身份直接当路径。非现行落点不自动改写；路径调整须另核范围与授权。

### 来源核对

实体正文不写「来源身份」或 `## 依据与证据`（[ADR-001](okf.md#来源核对)）。来源位置与版本在 distill/archive 等过程材料核对，见 [modules/knowledge/instance/contracts/okf.md#来源核对](okf.md#来源核对)。业务 `knowledge/**` 内 Markdown 链仍须遵守 [引用规范](../../federation/contracts/federation.md)。联邦写入不另建操作日志，见 [联邦配置](../../federation/contracts/federation.md)。Profile 契约见 [Profile v2](profile.md)。

元库按被处理层使用 `enterprise|business|system|application` 文档根，不把本仓 `.docsconfig` 的默认层当作所有对象的落点。TODO 仅记录开放动作，不能替代过程来源核对。

## overview

四层统一使用 `{DOC_DIR}/knowledge/overview/{NAME}-overview.md`。表结构、层级内容边界、章节顺序与共用增量语义只在 [modules/knowledge/instance/contracts/overview.md](overview.md) 维护；各技能维护自身输入、写入与回写方式。

## 知识流水线

此节仅提供入口顺序，执行规则由各技能维护：

1. [kb-link](../../../../skills/kb-link/SKILL.md)：登记清单、建槽位；`--check` 只读检查，异常槽位逐项 `--repair`。内容更新走下级仓普通 Git 工作流；槽位维护不访问远端、不改 Git 状态。
2. [kn-distill](../../../../skills/kn-distill/SKILL.md)：从槽位上行提炼到目标层 overview，不写 DISTILL-LOG；来源核对见 [知识证据](okf.md#来源核对)。非槽位源走 [kn-extract](../../../../skills/kn-extract/SKILL.md)，消费登记不自动加入槽位蒸馏。适用层见 [modules/knowledge/instance/contracts/overview.md](overview.md#写入能力)。
3. [kn-tag](../../../../skills/kn-tag/SKILL.md) 标记关键词、摘录架构；[kn-archive](../../../../skills/kn-archive/SKILL.md) 归档到本层五视角。

## SDD 与 KNOWLEDGE_TYPE

| KNOWLEDGE_TYPE | 阶段目录 | 不建立 |
| --- | --- | --- |
| `enterprise` | `domains/`、`adr/` | analysis / srs / requirements |
| `business` | `solutions/`、`adr/` | analysis / srs / requirements |
| `system` / `application` | `analysis/`、`srs/`、`requirements/REQUIREMENT-{IDEA-ID}/`、`adr/` | solutions |

系统/应用由 `/sdx-analysis` 从原始输入写七章 ANALYSIS（不等 SOLUTION），`/sdx-srs` 写 SRS、`/sdx-fsd` 写 FSD；PRD/ASD/TDS 落 requirements。DSD 只落应用库；系统 ASD 内列应用承接清单。样例为 `analysis/ANALYSIS-EXAMPLE.md`、`srs/SRS-EXAMPLE.md`。IDEA-ID 见[命名规范](identity.md#2-idea-id)。

功能规约 `FSD-*.md` 落在 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/`；库根 `specs/` 不再是规约落点。

企业 domains 表达 BD/BSD-L1 如何支撑 VC；业务 solutions 承载七章解决方案分析，含交付包切分、跨系统承接和方案级交付计划。系统联邦 ASD 概要与应用详设的分工见 [中央规约只读消费](../../../sdx/architecture/contracts/central-spec.md)。可选会话稿另遵 [modules/core/collaboration/contracts/documents/sdd-convention.md](../../../core/collaboration/contracts/documents/sdd-convention.md)。
