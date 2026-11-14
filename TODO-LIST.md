# TODO-LIST

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [grilling-skill.md § TODO-LIST](agent/references/grilling-skill.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 知识库治理契约的工具接入（2026-10-28）

以下按条目状态推进；工具安装、消费库升级与真实实体迁移另行授权。

- [ ] **隔离行为评测已完成，真实消费环境待授权**：已更新受影响评测并验证旧格式兼容与新增契约；真实安装 Agent 资源、升级消费库及刷新索引/可视化尚未执行。
  - 已新增 [10 组隔离行为场景](agent/scripts/tests/behavior-evals/README.md)，覆盖四层安装、旧格式、消费范围、恢复、证据生命周期、升级门禁和重装保护；采用临时 HOME、元库副本、工作区与独立评分。
  - 2026-11-07 首次尝试全部 10 组超时，均为 `not_run`；2026-11-09 修正隔离执行与评分环境后重跑，[10 组均通过](agent/scripts/tests/behavior-evals/results-2026-11-09.json)，每个结果均核验现存 `score.json=passed`。该结果仅覆盖临时夹具，不替代真实消费库安装、升级、索引/可视化刷新。
