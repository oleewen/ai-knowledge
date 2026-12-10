# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [protocols/cycle/grilling.md § TODO-LIST](agent/protocols/cycle/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 知识库治理契约的工具接入（2026-10-28）

以下按条目状态推进；工具安装、消费库升级与真实实体迁移另行授权。

- [ ] **真实消费环境结构升级已闭环，正式版本评估待完成**：7 个消费库均已达到本地链接 0 错误、统一校验 `FAIL=0`，且实体 ID/路径全部大写；旧可视化产物不再作为本项门禁。
  - 共享 Agent 已同步最新的 `docs-okf` frontmatter 与统一校验入口；旧目录产物已退役，OKF 回归通过。
  - `policy-spec`、`policy-directive`、`policy-charge-docs`、`policy-rebate-docs`、`policy-vas-docs` 的 `DESIGN.md` 为 `2026.1111.0`。
  - `policy-docs`、`zto-docs` 仍为 `2026.1020.1`；统一校验已 FAIL=0，但尚未完成 `can_advance_version=true` 所需的人工兼容评估。
  - 剩余状态为事实复核、联邦覆盖和兼容评估的 `UNVERIFIED/NOT_RUN`，不再存在结构、引用或关系 FAIL。
  - 重复检出 `policy-vas-docs-for`、重复 EXAMPLE 子树和各仓 `.docs-init` 已按用户授权删除。
  - 详细逐库日志与迁移映射见 `.superpowers/sdd/2026-11-14-real-consumer-upgrade/`。

### 本体引擎化与规则单一事实源（2026-12-10）

设计见 [agent/specs/2026-12-10-ontology-ssot-design.md](agent/specs/2026-12-10-ontology-ssot-design.md)；三期按序推进，实施与消费库迁移另行授权。

- [ ] **第①期：机器块归一**：跨层集合改推算，首次定义层归 `governance.md` 机器块，等价散文表改生成视图，`okf_lib` 三表改派生。
- [ ] **第②期：引擎切换**：SHACL 内嵌 `validate-knowledge`，并跑对照零差异后删除旧规则段，TTL 不再入库。依赖第①期。
- [ ] **第③期：Profile 瘦身**：实体必填字段减为六个并入 `ai-knowledge/v2`，宽进严出。依赖第①期，排在第②期之后。
- [ ] **评估同层反向边单侧化（ADR 候选）**：只写正向动词、反向由索引或本体派生；涉及 11 类实体的必填反向字段、模板与 `docs-build`。未评估，不在上述三期范围内。

### 旁路备忘（2026-12-05）

> 顺手记下；未评估优先级、依赖与执行条件。

- [x] **按知识库目录结构重建五份 INDEX-GUIDE**：允许各层章节不同，保留 docs-build 实体块与完成锚点。

### 旁路备忘（2026-12-10）

> 顺手记下；未评估优先级、依赖与执行条件。

- [ ] **确认 OKF bundle 能否定义为 OKF formatter**：判断该定义是否成立，并厘清 bundle 与 formatter 的概念边界。
- [ ] **按 docs-indexing 功能重新推荐命名**：依据 `agent/skills/docs-indexing/` 的职责，重新审定名称并给出推荐理由。
