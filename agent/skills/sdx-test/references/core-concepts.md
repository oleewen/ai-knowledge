# 核心概念（sdx-test）

## 库类型与落点

`.docsconfig` 及 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md) 决定文档根。

| `KNOWLEDGE_TYPE` | TDD 落点 |
| --- | --- |
| `system` | 系统库 `requirements/`；按本系统需求、集成与影响面设计测试 |
| `application` 或未设置 | 应用库 `requirements/`；按本应用需求与实现契约设计测试 |
| `solution` / `company` | 本层无 `requirements/`；先定位承接的系统或应用库，不新建错误阶段目录 |

用户目标与配置冲突时确认实际库，不静默改配置。只读校验点名文件不改变其落点。

## IDEA-ID 与路径

沿用 PRD 的 IDEA-ID 和 MVP；命名语法见 [modules/knowledge/instance/contracts/identity.md](../../../modules/knowledge/instance/contracts/identity.md#2-idea-id)。

| 项目 | 对应值 |
| --- | --- |
| TDD 路径 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/TDD-{IDEA-ID}-{N}.md` |
| `id` | `TDD-{IDEA-ID}-{N}`，与文件名一致 |
| `parent` | 同链 `PRD-{IDEA-ID}-{N}` |
| `mvp_phase` | `MVP-{N}`，与目录及 N 一致 |

文首元数据以 [模板](../assets/tdd-template.md) 为准。DSD/ASD 在 §1.1 引用实际位置，不伪造缺失文档或新增元数据字段。

## TC 编号

| 前缀 | 用途 |
| --- | --- |
| `TC-{NNN}` | 功能 |
| `TC-API-{NNN}` | 接口 |
| `TC-BR-{NNN}` | 业务规则 |
| `TC-EX-{NNN}` | 异常 |
| `TC-PERF-{NNN}` | 性能 |
| `TC-REG-{NNN}` | 回归 |

保留已有 ID；新增按各序列分配。检查重复、引用与连续性，历史空号说明原因；编号数量不是覆盖率。

## depth

这是写作深度参数，不是校验脚本选项。

| 值 | 含义 |
| --- | --- |
| `quick` | 聚焦已选范围与关键风险；用例补段可用此值并在摘要说明 |
| `standard` | 默认；按变更需要检查六类用例，不适用项写理由 |
| `deep` | 对适用的性能、安全、并发和异常风险加细 |

深度不改变已确认范围、验收条件或必需风险覆盖；六章结构见模板，当前段粒度见 [gates.md](gates.md)。

## 用例与追溯

保留模板六章及固定小节；不适用说明原因，未解决标待澄清。生成遵循 [精简原则](../../../modules/core/writing/contracts/simplify.md)，逐项验收以模板 §6.2 为准。

- 先读 PRD 与变更影响面，再按当前用例类型读取 DSD/ASD 的相关契约；不通读 knowledge 全树。
- 用例应能复现：前提、输入/触发、步骤或动作、可判断的预期结果、优先级与来源。简表缺少的条件在同组说明中补齐。
- 功能对齐 US/FR；规则对齐 BR；接口对齐真实 API 及错误码、幂等；异常与回归指向设计风险或变更影响面。引用不等于已证实覆盖。
- 正常、关键异常与边界按风险覆盖；接口组评估参数、权限、幂等、并发及依赖异常。不把无证据的响应码或字段写成预期。
- 回归按核心流程、直接影响、间接影响说明验证顺序与原因；与 §1.2 范围一致。
- 数据说明边界/异常值、规模、来源与脱敏；环境说明版本、依赖、Mock 行为及与设计的差异。进出标准须可检查并与策略互证。

## 覆盖目标

以下为**可调整规划默认值**，不是所有项目的验收硬门槛，也不是实测结果：

| 层次 | 默认目标 |
| --- | --- |
| 单元 | 行覆盖率 ≥80% |
| 集成 | 接口覆盖率 100% |
| 端到端 | 核心场景覆盖率 100% |

在 §1.3 明确适用层次、统计分母、排除项及目标来源；优先沿用项目已有要求，调整须同步 §5。没有执行证据时只记目标，不写“已达标”。

## 写作判断

TDD 写“测什么、如何判断”，不复制完整 OpenAPI、DDL 或上游故事，不生成自动化实现。缺基线按 [workflow.md](workflow.md#输入与缺口) 处理；测试预期与上游矛盾时先澄清，不借测试设计暗改产品或接口语义。写法采用共享精简原则与 [质量清单受众要点](quality-checklist.md)。
