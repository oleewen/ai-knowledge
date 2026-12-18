# 知识库布局契约（Agent SSOT）

> **职责**：四层文档根、实体物理路径、索引落点与阶段目录。
> **边界**：实体归属见 [modules/knowledge/ontology/model/contracts/governance.md](../../ontology/model/contracts/governance.md)；字段见五视角 meta；文件格式见 [modules/knowledge/instance/contracts/okf.md](okf.md)；联邦清单见 [modules/knowledge/federation/contracts/federation.md](../../federation/contracts/federation.md)；overview 表结构见 [modules/knowledge/instance/contracts/overview.md](overview.md)。

**最后更新**: 2026-12-07

## 四层文档根

四层知识均落 `{DOC_DIR}/knowledge/`。下表使用元库目录名；消费库以 `.docsconfig` 的 DOC_DIR 为文档根。

| 层 | 人类入口 | 联邦槽位 |
| --- | --- | --- |
| 公司 | [README](../../../../../company/README.md) · [DESIGN](../../../../../company/DESIGN.md) | `company/solution-slots/solution-{NAME}/` |
| 解决方案 | [README](../../../../../solution/README.md) · [DESIGN](../../../../../solution/DESIGN.md) | `solution/system-slots/system-{NAME}/` |
| 系统 | [README](../../../../../system/README.md) · [DESIGN](../../../../../system/DESIGN.md) | `system/application-slots/application-{NAME}/` |
| 应用 | [README](../../../../../application/README.md) · [DESIGN](../../../../../application/DESIGN.md) | 无 |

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
| 实体台账 | 各视角 README；视角导航在 INDEX-GUIDE.md 实体导航，由 docs-build 维护 |
| 阶段说明 | 各阶段目录 README |
| ADR | 四层各自 `adr/`；命名与台账见 [modules/sdx/decision/contracts/adr.md](../../../sdx/decision/contracts/adr.md) |

**实体目录父级**：从正文关系段先取同层 `parent`，没有则取同层 `implements_to`；frontmatter 不另写路径父级。跨层关系仅在下表明确的宿主场景提供已核实宿主 ID，不沿跨层父链普遍推导本层路径。有子概念的父实体与子实体尽量在父层目录可见。上层 ID 可以作宿主目录或普通导航，不能复制上层实体。

### 各层路径差额

下表相对各层 `knowledge/`；仅定义物理落点，不重复实体归属与关系语义。

| 层 / 视角 | 路径差额 |
| --- | --- |
| 公司 / 业务 | `business/BD/{BD-ID}/{BD-ID}.md`，BSD-L1 同域目录；`business/BL/{BL-ID}.md`；`business/{VC-ID}/`，CAP 可同 VC 目录或在 CAP/ 子目录 |
| 公司 / 技术 | `technical/TPL/{TPL-ID}.md` |
| 解决方案 / 业务 | BSD-L2：`business/BS/{L1宿主}/{ID}/{ID}.md`；BS：`business/BS/{ID}.md`。BSD-L2 新建时从已核实 L1 `parent` 取得显式宿主，不从子 ID 换后缀猜名。既有实体沿用核实后的实际目录链（含既有 `BSD-*-L1` 宿主目录名）；目录名不反推关系。缺宿主或显式宿主与既有落点冲突时停止生成并澄清 |
| 解决方案 / 产品 | PL：`product/{PL-ID}/{PL-ID}.md`；PD：`product/{PL-ID}/{PD-ID}.md`；BP/BSP 保持 BP/ 类型桶 |
| 解决方案 / 技术 | `technical/TS/{ID}.md` |
| 系统 / 业务 | `business/BSD-{L2}/BSD-{L3}/BSD-{L3}.md`，其下 BC/AGG/AB；L2 仅宿主，不加 L1 段，不落 L2 实体；聚合使用普通 README/index |
| 系统 / 产品 | 可留 `product/PD-{NAME}/` 宿主，其下 PM 目录承载 FT/FR/UC/BR |
| 系统 / 应用 | `application/SYS-{NAME}/APP-{NAME}/MS-{NAME}/`；既有扁平 MS-*.md 仅在完整身份能唯一解析且路径不冲突时保留 |
| 系统 / 数据 | `data/MDG-{NAME}/DS-{NAME}/`，承载 DS/ENT；MDG 为宿主 |
| 应用 / 接口 | 新建采用 `application/{APP-ID}/{MS-ID}/{API-ID}/{API-ID}.md`，APP/MS 仅目录宿主。既有 `application/{MS-ID}/` 可在归属链核实且路径不冲突时保留，不自动改写 |

未单列的实体遵通用落点及现有层模板；ID 字面规则见 [modules/knowledge/instance/contracts/identity.md](identity.md)。

身份与物理路径分开：限定身份不是 href，目录名不能替代归属证据；完整身份到已有文件须核对台账。共享解析器已支持限定身份与现行 API 落点；新建须传已核实的 APP/MS 宿主链，不能把完整身份直接当路径。非现行落点不自动改写；路径调整须另核范围与授权。

### 来源核对

实体正文不写「来源身份」或 `## 依据与证据`（[ADR-001](okf.md#来源核对)）。来源位置与版本在 distill/archive 等过程材料核对，见 [modules/knowledge/instance/contracts/okf.md#来源核对](okf.md#来源核对)。业务 `knowledge/**` 内 Markdown 链仍须遵守 [引用规范](../../federation/contracts/federation.md)。联邦写入不另建操作日志，见 [联邦配置](../../federation/contracts/federation.md)。Profile 契约见 [Profile v2](profile.md)。

元库按被处理层使用 `company|solution|system|application` 文档根，不把本仓 `.docsconfig` 的默认层当作所有对象的落点。TODO 仅记录开放动作，不能替代过程来源核对。

## overview

四层统一使用 `{DOC_DIR}/knowledge/overview/{NAME}-overview.md`。表结构、层级内容边界、章节顺序与共用增量语义只在 [modules/knowledge/instance/contracts/overview.md](overview.md) 维护；各技能维护自身输入、写入与回写方式。

## 知识流水线

此节仅提供入口顺序，执行规则由各技能维护：

1. [docs-link](../../../../skills/docs-build/SKILL.md)：登记清单、建槽位；`--check` 只读检查，异常槽位逐项 `--repair`。内容更新走下级仓普通 Git 工作流；槽位维护不访问远端、不改 Git 状态。
2. [docs-distill](../../../../skills/docs-build/SKILL.md)：从槽位上行提炼到目标层 overview，不写 DISTILL-LOG；来源核对见 [知识证据](okf.md#来源核对)。非槽位源走 [docs-extract](../../../../skills/docs-build/SKILL.md)，消费登记不自动加入槽位蒸馏。适用层见 [modules/knowledge/instance/contracts/overview.md](overview.md#写入能力)。
3. [docs-tag](../../../../skills/docs-build/SKILL.md) 标记关键词、摘录架构；[docs-archive](../../../../skills/docs-build/SKILL.md) 归档到本层五视角。

## SDD 与 KNOWLEDGE_TYPE

| KNOWLEDGE_TYPE | 阶段目录 | 不建立 |
| --- | --- | --- |
| `company` | `domains/`、`adr/` | solutions / analysis / features / requirements |
| `solution` | `solutions/`、`adr/` | analysis / features / requirements |
| `system` / `application` | `analysis/`、`features/`、`requirements/REQUIREMENT-{IDEA-ID}/`、`adr/` | solutions |

系统/应用由 `/sdx-analysis` 从原始输入写七章 ANALYSIS（不等 SOLUTION），`/sdx-feature` 写六章 FEATURE；PRD/ASD/TDD 落 requirements。DSD 只落应用库；系统 ASD 内列应用承接清单。样例为 `analysis/ANALYSIS-EXAMPLE.md`、`features/FEATURE-EXAMPLE.md`。IDEA-ID 见[命名规范](identity.md#2-idea-id)。

功能规约 `FUNCTION-*.md` 落在 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/`；库根 `specs/` 不再是规约落点。

公司 domains 表达 BD/BSD-L1 如何支撑 VC，不放 SLN；解决方案 solutions 承载七章解决方案分析，含交付包切分、跨系统承接和方案级交付计划。系统联邦 ASD 概要与应用详设的分工见 [sdx-architect core-concepts](../../../../skills/sdx-design/references/core-concepts.md#knowledge_type-与-asd--dsd)。可选会话稿另遵 [modules/core/collaboration/contracts/documents/sdd-convention.md](../../../core/collaboration/contracts/documents/sdd-convention.md)。
