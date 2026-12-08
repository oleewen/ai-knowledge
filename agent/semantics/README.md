# 语义契约（semantics）

> 知识库实体、关系、校验与 ADR 的**语义真源**；物理落点见 [layouts/knowledge/tree.md](../layouts/knowledge/tree.md)，产出流程见 [protocols/](../protocols/README.md)。

## 组件

| 路径 | 职责 |
| --- | --- |
| [governance/governance.md](governance/governance.md) | 层职责、联邦、冲突与身份迁移 |
| [governance/glossary.md](governance/glossary.md) | 术语与实体缩写登记 |
| [governance/naming.md](governance/naming.md) | ID、完整身份与命名 |
| [governance/architecture.md](governance/architecture.md) | 架构原则 MP/AP（Architecture Board） |
| [governance/principles.md](governance/principles.md) | 知识库原则 KP-* |
| [schema/okf.md](schema/okf.md) | OKF 分型、实体 Profile、**来源核对** |
| [schema/okf-index.md](schema/okf-index.md) | docs-okf 文件级索引、SQLite、trust-v2 与查询契约 |
| [schema/overview.md](schema/overview.md) | overview 叙事规范 |
| [schema/relations.md](schema/relations.md) | 实体关系模型 |
| [schema/perspective-meta.md](schema/perspective-meta.md) | 五视角字段细则 |
| [linking/federation.md](linking/federation.md) | 引用边界与联邦清单 |
| [quality/validation.md](quality/validation.md) | 统一校验契约 |
| [quality/profile.md](quality/profile.md) | Profile `ai-knowledge/v2` 与采用记录 |
| [adr/adr.md](adr/adr.md) | ADR 编写约定与模板 |

## 提取与构建真源分工

| 决策 | 真源 |
| --- | --- |
| 层职责、首次定义层 | [semantics/governance/governance.md](governance/governance.md) |
| 关系字段、允许边 | [semantics/schema/relations.md](schema/relations.md) |
| 引用边界与跨层链接 | [semantics/linking/federation.md](linking/federation.md) |
| 实体 ID 语法 | [semantics/governance/naming.md](governance/naming.md) |
| 实体缩写与别名 | [semantics/governance/glossary.md](governance/glossary.md) |
| 字段必填性与视角细则 | 当前视角 meta，入口见 [extraction-rules.md](../skills/docs-build/references/extraction-rules.md) |
| 文件落点 | [layouts/knowledge/tree.md](../layouts/knowledge/tree.md)；生成函数 `okf_lib.entity_relpath` |
| frontmatter、正文分段 | [semantics/schema/okf.md](schema/okf.md) |
| 校验上下文、分项状态与兼容证据 | [semantics/quality/validation.md](quality/validation.md) |
| 来源核对（过程材料，无正文证据段） | [semantics/schema/okf.md#来源核对](schema/okf.md#来源核对) |

层职责、关系与引用分别按上表真源执行，视角 meta 补充本视角字段。资源使用关系包括 `PD.uses_to MDG|TS`；消费其他 SYS 由消费方 `PD.uses_to SYS` 单边声明，`SYS.used_by` 派生，不要求手工回写。SYS 归属映射仍按关系真源维护，不因多方消费增加 parent。遇到无法判定的冲突先澄清。

## 证据与置信度

| 等级 | 依据 | 落盘规则 |
| --- | --- | --- |
| high | 已读代码、配置或明确的主定义事实 | 达到阈值且必需关系可核实时落盘 |
| medium | 已读文档可支持的推导 | 达到阈值时注明推导依据 |
| low | 间接或不完整依据 | 仅在用户选择 low 且存在可核依据时保留不确定性；不写成已确认事实 |

未读路径、缺父级或无依据的候选，无论置信度均不生成正式实体；列待确认。协议、Topic、Cron 等可选细节缺失不自动判失败。业务正文不设「依据与证据」/来源身份（ADR-001）；来源核对见 [知识证据](schema/okf.md#来源核对)。不强制增加 JSON 或 frontmatter 证据数组。

## 增量与一致性

- ID 复用优先；按[命名规范](governance/naming.md)核对完整身份：APP 在当前治理联邦内唯一、MS 在 APP 内唯一、API 在 MS 内唯一，其余实体全局唯一。别名不替代身份，宿主歧义先核实。
- 只跳过已核实来源未变的实体。重提时保留人工维护的有效内容，报告变化原因。
- 应维护的反向关系在当前授权范围内则同步；消费方 PD→SYS 的反向按规则派生。范围外核验列依赖，重新确认后处理，不静默改前序批次或上层库。
- README 行来自实体文件；INDEX 只写导航，不维护 §1–§4 实体扫描表。

## 失败处理

| 情形 | 处理 |
| --- | --- |
| 主 INDEX 缺失 | 停止提取，转 docs-indexing |
| 输出路径不明或不可写 | 停止并报告具体路径；不回退到技能安装仓 |
| 当前已确认目录尚不存在 | 在授权路径内创建 |
| ID/别名冲突、必需关系缺失 | 列候选与影响，停止受影响实体；不自动改名 |
| 当前单元部分成功 | 保留成功内容与失败清单，修复后重验，不推进下一批 |
| 旧聚合文件存在 | 仅提示迁移；删除需单独确认 |
