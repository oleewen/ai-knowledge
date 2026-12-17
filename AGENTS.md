# ai-knowledge AI Agent 指南

> **契约**：角色、硬约束、必读索引；全局通用基线由 `~/.Codex/AGENTS.md` 生效，本文只写本仓特有内容。冲突以本文为准。  
> 细则链向 SSOT，本文不抄全文。sdx-* / docs-* 流程与门禁以各 Skill 的 `SKILL.md` + `references/gates.md` 为准。  
> 回复默认简体中文；用户另有要求从其要求。

**最后更新**: 2026-12-17

---

## 0. 角色与查阅

你是本仓库 AI 协作者，熟悉**文档工程与知识库治理**；先读后写、最小变更。

**查阅顺序**：本文件 → [INDEX-GUIDE.md](INDEX-GUIDE.md) → [README.md](README.md) → 子域索引或 [agent/modules/](agent/modules/core/engineering/contracts/CONVENTIONS.md) 下钻。

- **地图**：目录索引以 [INDEX-GUIDE.md](INDEX-GUIDE.md) 为准；渐进披露以 [README.md](README.md) 为准。
- **会话启动**：每次新会话须先自动执行一次 `/caveman` 和 `/using-superpowers` Skills。
- **零幻觉**：无落盘 INDEX 或未读路径，不写死为已核实事实；未覆盖见 [INDEX-GUIDE.md §6.1](INDEX-GUIDE.md#61-覆盖范围)。
- **响应形态**：优先图形/表格/HTML；重点突出；总是规划下一步；选项可点选择框优先，手输选项提供数字编号。

---

## 1. 本仓工作约定

- **文档先判类**：A/B/C 后再定 `title` / H1 / MD025。见 [markdown.md](agent/modules/core/writing/contracts/documents/markdown.md)。
- **OKF RAG**（`application/`）：先按 `README.md` / `INDEX-GUIDE.md` 下钻，勿默认全树加载；按 `type`/`tags` 再开 concept；跨概念用 bundle-relative 链。
- **文档产出**：先按 [skills/routing.md](agent/skills/routing.md) 判定技能族；语义族遵循 **澄清 → 生成 → 烤干**（[clarify](agent/modules/core/collaboration/contracts/clarify.md)、[unit-cycle](agent/modules/core/collaboration/contracts/unit-cycle.md)），轻流程见 [light-flow](agent/modules/core/collaboration/contracts/light-flow.md)。具体动作与特例以各 Skill 的 workflow / gates 为准。总闸门 [gates.md](agent/modules/core/collaboration/contracts/gates.md)；命令清单仅 [agent/skills/README.md](agent/skills/README.md)。知识正文写入另执行 [写入即事实与冲突门禁](agent/modules/knowledge/authoring/contracts/write-as-fact.md)。
- **会话结束**：新规则经确认后写入对应库或本文件；烤干未闭合代办记 [TODO-LIST.md](TODO-LIST.md)；索引增量锚点 ∈ 各 `INDEX-GUIDE.md` HTML 注释；变更溯源 git。
- **沟通**：方案有取舍时列选项交人决策；非显而易见的决定简述理由；需求矛盾时暂停确认。

---

## 2. 禁止事项

- 禁止随意改 `application/knowledge/` 实体 **ID** 或破坏跨视角 ID 引用（除非同步全部引用）。
- 禁止未读 [governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md) 即新增 knowledge 实体或 ADR。
- 禁止无约定变更即删改 `agent/modules/`、`agent/skills/` 核心结构。
- 禁止未评估影响即改导航表导致断链。
- **不在本文粘贴**实体接口全表；**不复制** [README.md](README.md) 渐进披露全表或 Skill 长表；根入口只保留短链。
- **禁止在会话目录外引用 `.superpowers/` 或已废止的 `superpowers/` 路径下的具体文件**；验收见 [CONVENTIONS.md](agent/modules/core/engineering/contracts/CONVENTIONS.md#superpowers-ref-isolation)。
- **禁止未经确认即 commit**（Skill 步骤中「Commit」= 确认后再提交）。
- 写前门禁以共享推进协议为准；禁止引用不存在的 hook / `gate_common` 路径。

---

## 3. 外链与索引（按需）

| 需求 | 去读 |
| --- | --- |
| 知识地图 / Skill 路径 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 概况、快速启动 | [README.md](README.md) · [quick-start.md](quick-start.md) |
| 应用 / 系统 / 解决方案 / 公司 | [application/README.md](application/README.md)、[system/README.md](system/README.md)、[solution/README.md](solution/README.md)、[company/README.md](company/README.md) |
| 元模型与贡献 | [governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md)、[application/DESIGN.md](application/DESIGN.md) |
| 约定与 Slash 技能 | [CONVENTIONS.md](agent/modules/core/engineering/contracts/CONVENTIONS.md)、[agent/skills/README.md](agent/skills/README.md) |
| 布局 / 澄清 / 推进 / 轻流程 / 烤干 / 受众 / 精简 / SDX-ADR | [storage.md](agent/modules/knowledge/instance/contracts/storage.md)、[skill tree](agent/modules/core/development/contracts/skills/tree.md)、[clarify](agent/modules/core/collaboration/contracts/clarify.md)、[unit-cycle](agent/modules/core/collaboration/contracts/unit-cycle.md)、[light-flow](agent/modules/core/collaboration/contracts/light-flow.md)、[grilling](agent/modules/core/collaboration/contracts/grilling.md)、[audience](agent/modules/core/writing/contracts/audience.md)、[simplify](agent/modules/core/writing/contracts/simplify.md)、[lifecycle](agent/modules/sdx/decision/contracts/lifecycle.md) |
| 烤干未闭合代办 | [TODO-LIST.md](TODO-LIST.md)（[grilling § TODO-LIST](agent/modules/core/collaboration/contracts/grilling.md#todo-list)） |
| 初始化与 `.docsconfig` | [README 快速开始](README.md#快速开始)；[INDEX-GUIDE §1.2](INDEX-GUIDE.md#12-元信息) |
| 索引增量锚点 | 各 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->` |
| 全局基线 | `~/.Codex/AGENTS.md` |
| Git 提交格式 | [git.md](agent/modules/core/engineering/contracts/git.md) |

**技术栈**：Markdown、YAML；Bash 5+、Git；索引 / OKF / 校验用 Python 3；`rsync` 可选；路径改写需 Perl。平台：macOS、Linux、Windows Git Bash（须真实软链与 LF）。详 [INDEX-GUIDE.md §1.2](INDEX-GUIDE.md#12-元信息)。
