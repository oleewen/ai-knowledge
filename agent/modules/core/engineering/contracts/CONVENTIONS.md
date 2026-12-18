# AI AGENTS 开发约定

> **结论**：本文是 `agent/modules/` 工程约定总入口；产出先判技能族，再按对应协议推进；闸门见 [modules/core/collaboration/contracts/gates.md](../../collaboration/contracts/gates.md)。

## 适用范围

适用于本仓库文档工程与知识库治理。

---

## 一、规则索引

| 分类 | 文件 | 说明 |
| --- | --- | --- |
| 编码与协作（Git） | [modules/core/engineering/contracts/git.md](git.md) | Conventional Commits、**提交前须经用户确认**、**SSH 优先** |
| 编码与协作（可选） | [coding/project-structure.md](coding/project-structure.md) | **按需**：目标工程采用 DDD/六边形时启用 |
| 编码与协作（可选） | [coding/java-guidelines.md](coding/java-guidelines.md) | **按需**：目标工程为 Java 时启用 |
| 编码与协作（可选） | [coding/maven-guidelines.md](coding/maven-guidelines.md) | **按需**：目标工程为 Maven 时启用 |
| 设计（`design/`） | [design/design-guidelines.md](design/design-guidelines.md) | 设计规则总纲 |
| 测试（`testing/`） | [testing/testing-guidelines.md](testing/testing-guidelines.md) | 测试策略总则 |
| 文档（A/B/C） | [modules/core/writing/contracts/documents/markdown.md](../../writing/contracts/documents/markdown.md) | `title` / H1 / MD025 分类细则 |
| 文档产出协议 | [modules/core/collaboration/contracts/gates.md](../../collaboration/contracts/gates.md) · [skills/routing.md](../../../../skills/routing.md) | 闸门与路由 |

---

## 二、关键约定（摘要）

### 1) 文件引用强校验

- `agent/` 内：相对当前文件。
- `agent/` 外：仓库根相对路径（由 `WORK_SPACE`/`REPO_DIR` 拼出，见 [docs-install/SKILL.md](../../../../skills/docs-install/SKILL.md)）。
- 自检：`bash agent/dev/tooling/tools/validate-link-reachable.sh`。

### 2) Skills 与脚本边界

- `skills/` 中 `SKILL.md` = 工作流定义，非可执行脚本。
- Slash 清单以 [../skills/README.md](../../../../skills/README.md) 为准。

### 3) Git：提交前确认与 SSH 优先

- **禁止**未获用户明确同意即 `git commit` / `git push`。细则 [modules/core/engineering/contracts/git.md](git.md)。
- 远程默认 SSH；`origin` 为 HTTPS 时 Agent 静默修正。

### 4) SDD 会话材料引用隔离

#### superpowers-ref-isolation

工程根 `.sdd/` 为各框架共用的会话材料区，不作为正式 SSOT。

- **禁止**：会话目录外不得引用 `.sdd/`、`.superpowers/` 或历史 `superpowers/` 下的任何具体文件。
- **验收**：`bash agent/dev/tooling/tools/forbidden-ref-outer.sh`。
- **细则**：[modules/core/collaboration/contracts/documents/sdd-convention.md](../../collaboration/contracts/documents/sdd-convention.md)。

### 5) 文档分类矩阵（`title` / `H1` / `MD025`）

新增或改造 Markdown 前**先判类**。细则 [modules/core/writing/contracts/documents/markdown.md](../../writing/contracts/documents/markdown.md)。

---

## 三、文档产出协议

闸门、技能路由、澄清→生成→烤干及轻流程的完整条文见：

- [modules/core/collaboration/contracts/gates.md](../../collaboration/contracts/gates.md)
- [skills/routing.md](../../../../skills/routing.md)

---

## 四、参考文档

- AI 协作说明：[../README.md](../../../../README.md)
- 知识库布局：[modules/knowledge/instance/contracts/storage.md](../../../knowledge/instance/contracts/storage.md)
- 语义契约：[../../../knowledge/README.md](../../../knowledge/README.md)
