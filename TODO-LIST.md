# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [protocols/cycle/grilling.md § TODO-LIST](agent/protocols/cycle/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 功能规约断代与消费库迁移（2026-12-11）

- [ ] **建立旧规约映射表并冻结 FUNCTION/引用迁移门禁**：本轮只细化任务文本，按 Q1=3 收敛为「只做映射表」，不落 FUNCTION、不迁移引用、不改 DSD、不删旧规约、不写入外库。存量旧规约 6 个（`policy-rebate-docs` 5、`policy-spec` 1）；原条目记载六库 `FUNCTION-*.md` 均为 0，六库完整清单未核实 / 待确认，不据此扩展范围。
  - 旧规约盘点表（已烤条目内的表与路径 = 落地必遵）：

  | 库 | 旧规约相对路径 | 已核实线索 | 来源 `APP` 实体 ID | 来源 `MS` 实体 ID | 备注 |
  | --- | --- | --- | --- | --- | --- |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-policy-configuration/MVP-1/specs/spec-asd-260720-policy-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-quote-configuration/MVP-1/specs/spec-asd-260720-quote-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-policy-mode-configuration/MVP-1/specs/spec-asd-260720-policy-mode-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260803-policy-category-configuration/MVP-1/specs/spec-asd-260803-policy-category-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260427-计费规约模块/MVP-1/specs/spec-asd-260427-1-policy-spec.md` | `policy-spec`（标题与 `id` 末段） | `APP-POLICY-SPEC` | `MS-POLICY-SPEC` | 历史契约副本 |
  | `policy-spec` | `docs/requirements/REQUIREMENT-260427-计费规约模块/MVP-1/specs/spec-asd-260427-1-policy-spec.md` | `policy-spec`（标题与 `id` 末段） | `APP-POLICY-SPEC` | `MS-POLICY-SPEC` | — |

  - 实体映射来源：用户在「创建 `policy-directive` / `policy-spec` 对应 APP 和 MS」轮次指定 `policy-directive` → `APP-REBATE-QUOTE` / `MS-REBATE-QUOTE`，`policy-spec` → `APP-POLICY-SPEC` / `MS-POLICY-SPEC`；后者已在 `policy-rebate-docs` 的 `docs/knowledge/application/SYS-POLICY-REBATE/APP-POLICY-SPEC/` 落盘九字段 APP/MS。ADR 台账、服务设计章节与 overview 已按 `ADR-20261214-01` 同步取代链；服务设计章节只摘录决策要点，ADR 正文仍是决策 SSOT。`policy-directive` → `APP-REBATE-QUOTE` 属用户指定映射，不改写既有实体正文；FUNCTION 的 `{APP}` / `{MS}` slug 与 DSD 迁移门禁仍待单独授权。
  - 消歧：`policy-directive` / `policy-spec` 是旧文件标题与 `id` 末段线索，不等于 FUNCTION 的 `{APP}`；按命名契约，APP 不等于仓名、槽位名或部署路径，`{APP}` / `{MS}` 必须为无连字符单段 slug，且正文须标注来源 APP/MS 实体 ID。当前表不臆造目标 `FUNCTION-*.md` 文件名或 slug。
  - 落 FUNCTION 硬阻塞：六份旧规约正文尚未标注来源 APP/MS 实体 ID；`policy-directive` 库无九字段 APP/MS 实体，`policy-spec` 库无任何 APP/MS 实体；逐项确认 APP/MS 后才可落 FUNCTION，本轮不落。
  - 历史契约处置按 Q2=2：具体语义未核实 / 待确认；仅确认不采用「废弃历史契约」口径；执行前回读原轮次或定向确认，`260427` 历史契约处置不得猜写。
  - 消费库迁移按 Q3=2：只保留为「待单独授权 TODO 草案」，不写入外库（含 `policy-rebate-docs`、`policy-spec`）。
  - 后续单独授权后的迁移门禁：取得真实 FUNCTION HTTP 链接、原始字节 SHA-256、Asia/Shanghai 确认时间和一致性状态后，才可迁移 DSD 的 `parent` / `architecture_ref` 与其余知识引用；旧规约迁移完成前不得删除。
- [ ] **收口六库记录并回勾**：逐库核对迁移结果、EXAMPLE DSD 处置和引用残留；六库 TODO 完成并经证据复核后，才可删除本节。

### 旁路备忘（2026-12-10）

- [ ] **补齐 SPARQL v1 其余能力**：首版按 Q23=SP2 仅实现 BGP、SELECT/ASK/CONSTRUCT、GRAPH、ORDER/LIMIT；后续补齐 FILTER、OPTIONAL、UNION、MINUS、FROM/FROM NAMED、属性路径、聚合、OFFSET、BIND、DISTINCT、REDUCED、VALUES 与 ORDER EXPRESSION，并补能力矩阵测试。

### 旁路备忘（2026-12-11）

- [ ] **按六阶段实现 ontology 合并序列**：不新建合并计划；以 `2026-12-11-ontology-schema-v2-implementation-plan.md` 与 `2026-12-11-meta-domain-ontology-extension-implementation-plan.md` 为源计划。
  - 阶段 1 基础契约：v2 Task 1–4。
  - 阶段 2 元本体/领域本体扩展：扩展 Task 1–3。
  - 阶段 3 集成实现：v2 Task 5–9 与扩展 Task 4–7 合并；五图、schema FTS、init/种子保护、CLI/文档各实现一次。
  - 阶段 4 集成验收：v2 Task 10 与扩展 Task 8 一次执行。
  - 阶段 5 字段重命名：将 `schema_version` 改为 `version`、`full_id` 改为 `id`，schema 版本保持 `2.0.0`；不保留旧键别名，旧输入硬失败并给出重写指引；文档侧按 `docs-revise` 同步，契约、代码、测试、示例及输出一并收口；SQLite/FTS 以空临时库重建验收并完成全套回归。
  - 阶段 6 `docs-okf` 退役 readiness：门禁未解除时只产出 readiness 证据、冻结 oracle 和消费库 TODO 迁移计划；不删除实现、不安装兼容 shim、不修改仓外消费库，删除须独立授权。
  - 执行门禁：实现开始时记录当前 HEAD、TODO diff/hash 和文件范围；每阶段通过对应测试/验收并记录证据后硬停，须明确“继续”才推进；未授权 commit 时可用“继续（不提交）”携带累计 diff；commit 逐次确认；不使用 `stash`。
