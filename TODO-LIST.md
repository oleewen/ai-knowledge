# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [protocols/cycle/grilling.md § TODO-LIST](agent/protocols/cycle/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 本体引擎化与规则单一事实源（2026-12-10）

三期按序推进，实施与消费库迁移另行授权。

- [ ] **第①期：机器块归一**：跨层集合改推算，首次定义层归 `governance.md` 机器块，等价散文表改生成视图，`okf_lib` 三表改派生。
- [ ] **第②期：引擎切换**：SHACL 内嵌 `validate-knowledge`，并跑对照零差异后删除旧规则段，TTL 不再入库。依赖第①期。
- [ ] **第③期：Profile 瘦身**：实体必填字段减为六个并入 `ai-knowledge/v2`，宽进严出。依赖第①期，排在第②期之后。
- [ ] **评估同层反向边单侧化（ADR 候选）**：只写正向动词、反向由索引或本体派生；涉及 11 类实体的必填反向字段、模板与 `docs-build`。未评估，不在上述三期范围内。
- [ ] **M3 模块拆分延后（本体 SSOT v2 终审波）**：拆分 `agent/skills/docs-ontology/scripts/ontology/query.py`（当前 1185 行）为 `ontology/dataset.py` 与 `ontology/trust_view.py`，拆分 `ontology/shadow.py`（1098 行）为 `shadow_model.py` 与 `shadow_compare.py`；保持公开符号重导出与现有绿色基线（docs-ontology 202/202、shadow 22/22）。理由：本波已改动这些模块的默认图、trust 与身份语义，结构性搬移须作为独立受审步骤。

### 功能规约断代与消费库迁移（2026-12-11）

架构规约 `spec-asd-*.md` 已在元仓退役，由功能规约 `FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}.md` 取代；唯一落点为 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/`。本节只覆盖仓外消费库的存量迁移，需单独授权。

- [ ] **消费库存量规约改名**：映射规则 `spec-asd-{IDEA-ID}-{N}-{app-name}.md` → `FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}.md`，`{APP}` / `{MS}` 取无连字符单段 slug，并在功能规约 §6 标注来源 `APP` / `MS` 实体 ID。
- [ ] **消费库存量 DSD 来源字段迁移**：删除 `architecture_ref` 字段，`parent` 改为 `FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}`；§1.1 补记功能规约的 HTTP 链接与 SHA-256 摘要及一致性状态。
- [ ] **消费库存量文件清单盘点**：真实文件与分布**未核实**，迁移前须逐库盘点、确认映射结果并取得授权。

### 旁路备忘（2026-12-10）

> 顺手记下；未评估优先级、依赖与执行条件。

- [ ] **按 docs-indexing 功能重新推荐命名**：依据 `agent/skills/docs-indexing/` 的职责，重新审定名称并给出推荐理由。
- [ ] **补齐 SPARQL v1 其余能力**：首版按 Q23=SP2 仅实现 BGP、SELECT/ASK/CONSTRUCT、GRAPH、ORDER/LIMIT；后续补齐 FILTER、OPTIONAL、UNION、MINUS、FROM/FROM NAMED、属性路径、聚合、OFFSET、BIND、DISTINCT、REDUCED、VALUES 与 ORDER EXPRESSION，并补能力矩阵测试。

### 旁路备忘（2026-12-11）

> 顺手记下；未评估优先级、依赖与执行条件。

- [ ] **按 docs-revise 将 OKF 字段 `schema_version` 改为 `version`、`full_id` 改为 `id`**：先收口契约键、代码、文档与示例的同步范围，确认后执行。
- [ ] **按序实现 ontology 会话实施计划**：先实现 `2026-12-11-ontology-schema-v2-implementation-plan.md`，再实现 `2026-12-11-meta-domain-ontology-extension-implementation-plan.md`；后者依赖前者完成。
