# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [protocols/cycle/grilling.md § TODO-LIST](agent/protocols/cycle/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 功能规约断代与消费库迁移（2026-12-11）

- [ ] **勾销 `policy-spec` 与 `policy-rebate-docs` 同名待办**：`policy-spec` 中央 `FUNCTION-260427-计费规约模块-1-policy-spec` 已作 DSD §1.1 主基线并只读消费，本库不下发副本，删除「生成并核验 FUNCTION」「收口消费库记录」；`policy-rebate-docs` 删除「收口消费库记录」。
  - 旧规约盘点表（已烤条目内的表与路径 = 落地必遵）：

  | 库 | 旧规约相对路径 | 已核实线索 | 来源 `APP` 实体 ID | 来源 `MS` 实体 ID | 备注 |
  | --- | --- | --- | --- | --- | --- |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-policy-configuration/MVP-1/specs/spec-asd-260720-policy-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-quote-configuration/MVP-1/specs/spec-asd-260720-quote-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260720-policy-mode-configuration/MVP-1/specs/spec-asd-260720-policy-mode-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260803-policy-category-configuration/MVP-1/specs/spec-asd-260803-policy-category-configuration-1-policy-directive.md` | `policy-directive`（标题与 `id` 末段） | `APP-REBATE-QUOTE` | `MS-REBATE-QUOTE` | — |
  | `policy-rebate-docs` | `docs/requirements/REQUIREMENT-260427-计费规约模块/MVP-1/specs/spec-asd-260427-1-policy-spec.md` | `policy-spec`（标题与 `id` 末段） | `APP-POLICY-SPEC` | `MS-POLICY-SPEC` | 历史契约副本 |
  | `policy-spec` | `docs/requirements/REQUIREMENT-260427-计费规约模块/MVP-1/specs/spec-asd-260427-1-policy-spec.md` | `policy-spec`（标题与 `id` 末段） | `APP-POLICY-SPEC` | `MS-POLICY-SPEC` | — |

  - 口径：用户指定 `policy-directive` → `APP-REBATE-QUOTE` / `MS-REBATE-QUOTE`，`policy-spec` → `APP-POLICY-SPEC` / `MS-POLICY-SPEC`；`policy-directive` 映射不改写既有实体正文。ADR 正文是决策 SSOT，服务设计章节只摘录决策要点。
  - 消歧：归属标签按已登记来源实体 slug 白名单解析，可含连字符；APP=MS 时省略 MS，MS 以 APP 为前缀时只写增量后缀，正文须标注来源 APP/MS 实体 ID。
  - 历史契约处置：`260427` 副本与本地 `spec-asd` 保留为历史接口契约附件，不得用于新实现、不作为现行 SSOT；不采用「废弃历史契约」口径。
- [ ] **`policy-vas-docs` 生成 5 份 FUNCTION 并替换知识实体引用**：登记归属标签白名单 `vas-quote` / `vas-charging` / `vas-receipt` / `vas-billing` / `vas-settle`（APP=MS 同名省略 MS 段），§6 标注 `APP-VAS-*` / `MS-VAS-*` 实体 ID；按现有 5 组 APP/MS 实体推造 5 个 `260902-0-*` 对应 FUNCTION 文件名，`validate-function --file` 失败再修，不伪造同链 ASD/PRD；替换 10 个知识实体的 `spec_asd` / 接口契约字段。4 个 ASD 需求规约表目标与 `260702-*` / `260902-2-*` 文件名未核实，登记差异、不替换、不删除。新 FUNCTION 不写 DSD §1.1 来源基线、不标「一致」，只跑 `--file` 结构校验与链接可达性。
- [ ] **七库收口并删除本节**：逐库核到「无 FUNCTION 生成 / 引用迁移剩余动作 + 元仓盘点表路径与实际一致 + `validate-function` / `validate-dsd` / 链接可达性通过」；七库同名 TODO 按勾销即删收口，证据复核后删除本节，落痕用 git。

### 旁路备忘（2026-12-10）

- [ ] **补齐 SPARQL v1 其余能力**：首版按 Q23=SP2 仅实现 BGP、SELECT/ASK/CONSTRUCT、GRAPH、ORDER/LIMIT；后续补齐 FILTER、OPTIONAL、UNION、MINUS、FROM/FROM NAMED、属性路径、聚合、OFFSET、BIND、DISTINCT、REDUCED、VALUES 与 ORDER EXPRESSION，并补能力矩阵测试。
