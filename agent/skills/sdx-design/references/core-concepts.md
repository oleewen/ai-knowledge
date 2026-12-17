# 核心概念（sdx-design）

## IDEA-ID 与身份

沿用上游 IDEA-ID；定义见 [sdx-analysis：IDEA-ID](../../sdx-analysis/references/core-concepts.md#idea-id)。

| 项目 | 对应值 |
| --- | --- |
| 直接上游 | 同链 `PRD-{IDEA-ID}-{N}.md`、`ASD-{IDEA-ID}-{N}.md` 与 `FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}.md` |
| DSD 路径 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/DSD-{IDEA-ID}-{N}.md` |
| `id` | `DSD-{IDEA-ID}-{N}`，与文件名一致 |
| `parent` | `FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}` |
| 来源基线 | §1.1 记录功能规约的 Git HTTP 链接与 SHA-256 摘要 |
| `mvp_phase` | `MVP-{N}`，与目录及上游阶段一致 |

`N` 为正整数。保留已有 ID；新增依现有序列分配 `DD-{NNN}`、`API-{NNN}`、`LOGIC-{NNN}`、`TBL-{NNN}`，核对重复与连续性。

## KNOWLEDGE_TYPE 与 DSD

先读取 `.docsconfig`。层级和阶段目录以 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md) 为准。

| `KNOWLEDGE_TYPE` | 执行落点 |
| --- | --- |
| `application` 或未设置 | 沿应用模式，将 DSD 写入已确认文档根的 `requirements/` |
| `system` | 系统层承接 PRD/ASD；确认负责应用及其路径，由应用库展开 DSD，不自动在系统库落详设 |
| `solution` | 本层只有 `solutions/` 交付阶段；定位负责应用，不创建 `requirements/` |
| `company` | 本层只有 `domains/` 交付阶段；定位负责应用，不创建 `requirements/` |

用户指定的目标若与配置冲突，先确认实际执行库；不静默改配置或推断应用目录。只读校验用户点名的已有 DSD 不改变其落点。

## 章节职责

结构由 [dsd-template.md](../assets/dsd-template.md) 定义；写作遵循 [精简原则](../../../modules/core/writing/contracts/simplify.md)。

| 章节 | 内容 |
| --- | --- |
| §1 设计概述 | 目标、约束、关键决策。与 ASD §1 可追溯一致；FUNCTION 依其 §1–§2 与 `refs` 承接，摘要须说明差异 |
| §2 详细设计 | 应用架构、API、业务逻辑、数据访问、非功能；全部实现级契约及其追溯在此维护 |
| §3 附录 | 变更历史、自查与必要补充，不承接移出的实现正文 |

保留固定章节；不适用写原因，未解决写待澄清。不另建 `specs/{service}/` 或独立详设 Markdown；功能规约只存于 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/`。

## 实现级条目

| 对象 | 至少说明 |
| --- | --- |
| API | 签名、请求/响应、校验、错误码与触发条件、幂等或无需幂等的理由、异常处理 |
| LOGIC | 业务规则、状态/时序、事务边界、一致性与失败恢复；必要图/伪代码，不铺源码调用细节 |
| TBL/DDL | 主键、字段/约束、审计字段、查询与索引依据；有缓存则明确失效与一致性 |
| 非功能 | 与上游相符的安全、性能、可观测约束；未确认指标标待澄清 |
| DD | 选项、结果、理由及影响；只比较真实可行路径，不扩大 MVP |

## 编号与证据

- 在条目附近指回 PRD 的 US/FR 与 ASD §3 对应行，或 FUNCTION 对应条目；不只在文首列文件名。
- 设计决策对齐需求，接口对齐用例，表变更对齐 FR，非功能对齐已确认需求。
- knowledge 实体用实际 ID；文档给文件与章节；代码给可核实位置。只读相关证据。
- 事实、方案与未知分开表达。技术或架构冲突按 [gates.md](gates.md) 处理，不靠 DD 编号把未确认选择写成定论。

## 写作判断

DSD 回答如何实现与失败如何处理。写法采用共享精简原则与 [质量清单受众要点](quality-checklist.md)。中央来源遵循 [只读消费契约](central-spec-source.md)。
