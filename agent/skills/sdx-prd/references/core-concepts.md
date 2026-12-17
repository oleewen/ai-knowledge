# 核心概念（sdx-prd）

## IDEA-ID

沿用上游 IDEA-ID；定义见 [sdx-analysis：IDEA-ID](../../sdx-analysis/references/core-concepts.md#idea-id)。

| 项目 | 对应值 |
| --- | --- |
| 直接上游 | `{DOC_DIR}/features/FEATURE-{IDEA-ID}.md` |
| PRD 路径 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/PRD-{IDEA-ID}-{N}.md` |
| `id` | `PRD-{IDEA-ID}-{N}`，与文件名一致 |
| `parent` | `FEATURE-{IDEA-ID}` |
| `mvp_phase` | `MVP-{N}`，与目录及 FEATURE 阶段一致 |

`N` 为正整数。IDEA-ID 可以含连字符，解析文件名时以最后一段数字识别 `N`。沿用既有实体编号，不因精简或补段重编号。

## 追溯关系

| 对象 | 对齐依据 |
| --- | --- |
| US | 当前 MVP 的 FR；规则引用 BR |
| UC | 与 US 双向映射；参与者使用业务角色 |
| BR | 继承 FEATURE 的规则；按需回溯其 ANALYSIS 或已引用 knowledge |
| EX | 指向流程步骤、触发条件与处理方式 |
| AC | 指向 US，包含可观察的验收条件 |
| NAC | 指向 §9 的指标与度量；不适用时说明理由 |

ANALYSIS / SOLUTION 是背景与溯源材料，不是 `parent`；只读取本段需要且已核实的内容。

## 术语快照

| 概念 | 口径 |
| --- | --- |
| 业务流程 | 主、分支、异常；角色与输入输出；规则用 BR 引用 |
| 用户故事 | 角色、能力、价值；可独立演示；正常与边界/异常 GWT |
| 用例 | 图与 UC 描述对应，含前后置、主成功与扩展场景 |
| 功能模块 | 业务能力域，不按前后端或中间件分层 |
| 深度 | `quick` 聚焦补段；`standard` 常规细化；`deep` 深化异常与验收。均保留模板和当前 MVP 边界 |

## 写作判断

PRD 回答角色如何完成任务、成功如何被验证。章节结构与逐章通过标准以 [prd-template.md](../assets/prd-template.md) 为准。写法采用共享 [精简原则](../../../modules/core/writing/contracts/simplify.md) 与 [质量清单受众要点](quality-checklist.md)。

| 原则 | 执行方式 |
| --- | --- |
| 当前 MVP | 以 FEATURE 的阶段范围与优先级为依据；后续能力只在范围说明中列出 |
| 证据优先 | 故事、流程与规则沿 [追溯关系](#追溯关系) 引用；冲突、缺失标待澄清，不补造事实 |
| 业务表达 | 写角色能力、输入输出与可观察结果；接口、DDL、选型交给 ASD/DSD |
| 按需加载 | 从目标索引进入，只读本段相关 FEATURE、背景和 knowledge |
| 模板稳定 | 保留十一章及必需小节；不适用说明理由，未完成标待补充 |
| 可测验收 | §9 给指标与度量，§10 对应故事和指标；未知标定待确认，不能用「快、稳定」等词替代 |

### 场景细化

- 流程节点简述动作并标 BR；规则正文集中 §7。跨系统交互说明业务边界、同步/异步、关键输入输出及回调
- UC 使用业务角色，列前后置与扩展场景；UC 与 US 双向引用
- US 具备独立演示价值，含正常和边界/异常 GWT；强依赖时提出拆并建议后确认
- 数据字典说明业务字段类型、必填、枚举与含义；状态定义含终态与非法转换策略，不写数据库表结构
- BR 互斥时说明优先级与化解策略；不能通过换编号掩盖冲突
