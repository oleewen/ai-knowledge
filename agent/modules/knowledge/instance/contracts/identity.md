# ID 命名规范

> **定位**：知识实体 ID 的**字面语法**与 IDEA-ID 格式（必遵）。  
> **不分管**：缩写/短义 → [modules/knowledge/ontology/model/contracts/glossary.md](../../ontology/model/contracts/glossary.md)；关系字段 → [modules/knowledge/ontology/model/contracts/relations.md](../../ontology/model/contracts/relations.md)；首次定义层 → [modules/knowledge/ontology/model/contracts/governance.md](../../ontology/model/contracts/governance.md)；引用边界 → [modules/knowledge/federation/contracts/federation.md](../../federation/contracts/federation.md)；目录树 / overview / 槽位 / 阶段路径 → [modules/knowledge/instance/contracts/storage.md](storage.md)；文件分型与 concept `type` → [modules/knowledge/instance/contracts/okf.md](okf.md)。

**适用范围**：`application/`、`system/`、`business/`、`enterprise/` 及联邦槽位 `system/application-slots/application-{NAME}/`、`business/system-slots/system-{NAME}/`、`enterprise/business-slots/business-{NAME}/` 下的 `knowledge/` 实体。

---

## 1. 实体 ID 格式

- **通用格式**：`{TYPE}-{NAME}`
  - `TYPE`：实体缩写，登记见 [modules/knowledge/ontology/model/contracts/glossary.md § 实体缩写登记](../../ontology/model/contracts/glossary.md#实体缩写登记)（如 `BD`、`DC`、`API`）
  - `NAME`：英文短名，建议大写 + 连字符
- **示例**：`BD-CHARGING-APPEAL`、`DC-ORDER-FULFILL`、`BC-BILLING-APPEAL-CORE`、`FT-BILLING-APPEAL-LIFECYCLE`、`APP-BILLING-APPEAL-SERVICE`、`ENT-T_BILLING_APPEAL`、`PD-K8S-PLATFORM`、`MW-KAFKA-ORDER-EVENTS`、`CMP-DUBBO-CLIENT`

特殊字面格式：

| 实体 | 格式 |
| --- | --- |
| BSD-L1 | `BSD-{NAME}` |
| BSD-L2 / BSD-L3 | 推荐 `BSD-{NAME}-L2` / `BSD-{NAME}-L3`；`-L2` / `-L3` 后缀可选，层级以 frontmatter `level` 为准 |
| API | `API-{NNN}` 或 `API-{NAME}-{NNN}` |
| ENT | `ENT-{NNN}` 或 `ENT-{NAME}` |

跨层**首次定义**见 [modules/knowledge/ontology/model/contracts/governance.md#各层聚焦摘要](../../ontology/model/contracts/governance.md#各层聚焦摘要)，不在本文件复述。

### 身份范围与限定引用

Profile v2 的 `id` 写完整身份，文件名 `{ID}.md` 使用局部标识；用于查重、目标解析和跨库引用的完整身份按下表确定。`/` 是限定身份分隔符，不代表文件路径，不写入文件名。API 变更主要 AS 时保留原身份。

治理侧按库、完整实体身份和可选局部标识定位条款。例如退款库的 `BR-refund` 内 `limit` 条款可由 GAP 引用。改标题或排序保留标识，改标识须迁移引用，旧标识退役且不得复用。同一宿主内标识冲突时拒绝更新。反查仅扫描可见治理记录，知识正文不复制台账。

| 实体 | 唯一范围 | 完整身份 |
| --- | --- | --- |
| APP | 当前治理联邦内唯一 | `APP-ID` |
| MS | 所属 APP 内唯一 | `APP-ID/MS-ID` |
| AS | 所属 MS 内唯一 | `APP-ID/MS-ID/AS-ID` |
| API | 所属 MS 内唯一 | `APP-ID/MS-ID/API-ID` |
| 其他实体 | 保持全局唯一要求 | 原实体 ID |

归属取已核实的 `MS.implements_to APP`、`AS.implements_to MS`、`API.implements_to MS`；每条归属恰好一个目标。TBL、MW、CMP 不采用 APP/MS 消歧，不把 `uses_to` 当所有权。APP 不等于仓名、槽位名或部署路径。

例：`APP-ORDER/MS-QUERY/API-001` 与 `APP-PAY/MS-QUERY/API-001` 是两个不同实体。跨文件引用 MS/AS/API 使用完整身份；关系目标类型取最后一段，不能用首段 APP 判断目标类型。同层 Markdown 链仍须解析到实际文件，并核对完整身份；跨层受 [引用规范](../../federation/contracts/federation.md) 约束。

既有裸 MS/AS/API ID 只有在已声明的查找范围内唯一且归属链已核实时才能补全；匹配多个目标或归属不明即停止受影响写入，不按扫描顺序任选。完整身份只能消歧，SSOT 文件定位还须核实实体台账及联邦登记，不能凭身份猜文件路径。

查重须报告实际覆盖的库与范围；未读取整个声明范围时不得宣称全局唯一。发现冲突先解决身份，不静默覆盖。归属前缀变化遵 [身份迁移与删除](../../ontology/model/contracts/governance.md#身份迁移与删除)。

### 本地预登记

无系统父库时，在本地应用上下文记录稳定的 APP ID、工程边界、各 MS 完整身份、职责及归属依据。先在本库查重，再用这些身份限定 AS 和 API。仓库重命名、拆类或新增部署实例不改身份。无 parent 的跨层引用只写完整 ID，不生成 HTTP 链接。

预登记不创建系统层 APP/MS 实体，也不证明联邦唯一。接入时按[独立建设与联邦接入](../../ontology/model/contracts/governance.md#独立建设与联邦接入)核对身份。

**工具接入边界**：统一校验、OKF 跨层定位、导航与可视化已共用完整身份目录；歧义候选不覆盖、不任选。AS 和 API 新建须落在现行 APP/MS 路径；非现行落点仅可只读核验，不得当作新建模板。`--move-identity` / `--to-owner` 仅输出身份、路径、引用及 dependency 登记影响与阻塞，不执行改写；用法见[统一知识校验](../../../../dev/tooling/tools/validate-knowledge.sh)。底层校验实现不代表本契约全部覆盖。

---

## 2. IDEA-ID

需求链统一标识：格式 `*-{YYMMDD}-{主题slug}` 中的 `{YYMMDD}-{主题slug}` 段。

各阶段类型前缀示例：`SOLUTION` / `ANALYSIS` / `REQUIREMENT`（目录）/ `SRS` / `PRD` / `ASD` / `FSD` / `DSD` / `TDS` 等。阶段目录落点见 [modules/knowledge/instance/contracts/storage.md](storage.md)。

功能规约文件名 `FSD-{IDEA-ID}-{N}-<归属标签>.md`，落点 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/`；归属标签由 `{APP}` 与 `{MS}` 的 slug 组成，可含连字符，须在文档内标注来源实体 ID。反解以最右纯数字段 `N` 为锚：其前为 `IDEA-ID`（可含连字符与数字），其后按当前可读 APP/MS 实体动态派生标签解析；标签冲突、上下文缺失或来源未核实时停止；`MS` 与 `APP` 同名时省略 `{MS}`，`MS` 以 `APP` 为前缀时只写去掉该前缀的增量后缀。

---

## 3. 引用字面量

跨文件、跨视角在映射字段中使用上述完整身份及 [实体关系模型](../../ontology/model/contracts/relations.md) 所列字段，不写显示名替代身份。Profile v2 的 `ontology.id` 写完整身份，文件名保留局部 ID。

业务 `*/knowledge/**` 跨层链形态（有 parent → HTTP / 无 parent → 纯 ID）见 [业务 knowledge 引用规范](../../federation/contracts/federation.md)，本文件不另定规则。
