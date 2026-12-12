# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [protocols/cycle/grilling.md § TODO-LIST](agent/protocols/cycle/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 功能规约断代与消费库迁移（2026-12-11）

- [ ] **确认 APP/MS 归属并完成 FUNCTION/引用迁移**：当前存量旧规约 6 个（`policy-rebate-docs` 5、`policy-spec` 1），六库 `FUNCTION-*.md` 均为 0；逐项确认 APP/MS 后才可落 FUNCTION。取得真实 FUNCTION HTTP 链接、原始字节 SHA-256、Asia/Shanghai 确认时间和一致性状态后，才可迁移 DSD 的 `parent` / `architecture_ref` 与其余知识引用；旧规约迁移完成前不得删除。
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
