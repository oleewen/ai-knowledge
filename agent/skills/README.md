# Cursor Skills 指南

## Slash 命令（Skills）

本目录下的命令均为 **Skill**（`SKILL.md` 工作流，由 Agent 执行），不是仓库 `scripts/` 下的 Bash 脚本。

- Skill 路径：`agent/skills/<skill-name>/SKILL.md`
- 命令名约定：目录名即 Slash 命令（如 `docs-indexing` → `/docs-indexing`）
- 调用方式：Chat 输入 `/` 选择，或 `@<skill-name>` 附加上下文
- **技能包目录结构**（必选/可选顶层、`references/` 职责、评测产物落点）：[skill-layout.md](../modules/core/development/contracts/skills/tree.md)
- **共通协议**（重闸门族）：参数向导 → **澄清 → 生成 → 烤干** → `C/M/G/F`（docs 另有 `S`）；语义性变更先确认。契约：[modules/core/collaboration/contracts/clarify.md](../modules/core/collaboration/contracts/clarify.md)、[modules/core/collaboration/contracts/unit-cycle.md](../modules/core/collaboration/contracts/unit-cycle.md)、[modules/core/collaboration/contracts/grilling.md](../modules/core/collaboration/contracts/grilling.md)、[CONVENTIONS.md §3](../modules/core/engineering/contracts/CONVENTIONS.md#三文档产出协议)
- **技能族名单与能力分工**：见 [skills/routing.md](routing.md)；轻流程动作见 [modules/core/collaboration/contracts/light-flow.md](../modules/core/collaboration/contracts/light-flow.md)。本入口只维护命令用途，不另定义协议绑定名单。
- **知识库布局**：[modules/knowledge/instance/contracts/storage.md](../modules/knowledge/instance/contracts/storage.md)

下表**只写差异**（产物、关键参数、特殊产物）；协议不逐行复述。

## 当前可用技能

| 分类 | 命令 | 差异要点 |
| ---- | ---- | ---- |
| 安装与升级 | `/agent-publish` | 只发行已验证且有变化的 Agent 包组合；记录精确锁、制品 SHA-256 与验收范围；不并入知识库发布或第三方技能更新 |
| 安装与升级 | `/agent-install` | 整棵 Agent 树；`--agents`/`--target`/`--scope`；默认 dry-run；轻流程 |
| 安装与升级 | `/docs-install` | 知识库同步 + `.docsconfig`；`--target`/`--scope`/`--type`/`--mode`；默认 dry-run；轻流程 |
| 安装与升级 | `/docs-upgrade` | 读 `.docsconfig` + `type: meta`，固定 main 发布线；选版本后按全量/增量分批升级；正文保本库；H2至H6 重填；已有真实体按同类型 `*-EXAMPLE*` 迁移 Profile；正文事实变化走写前冲突门禁；最后 global 路径收尾；禁指定路径与清空式 install |
| 安装与升级 | `/docs-publish` | 按四层 DESIGN 版本规则生成 `yyyy.MM.dd`；记录 `docs-publish` Git 提交；rebase、推送、快进合并 main，并创建下一 feature 分支 |
| 安装与升级 | `/skill-upgrade` | 生态 skills 追新（`npx skills update`）；无源经确认走 find-skills 补源；本仓 Agent 树 → `/agent-install`；轻流程 |
| 知识生成与构建 | `/docs-indexing` | 参数 `mode/depth/output/since`；按 `KNOWLEDGE_TYPE` 选用 `index-guide-templates`；产出 `INDEX-GUIDE.md` + 文内增量锚点（须列完整仓库根相对路径） |
| 知识生成与构建 | `/docs-agent` | 根 `README.md` + `AGENTS.md`；知识地图以已落盘 `INDEX-GUIDE.md` 为准，不再使用目录 `index.md` |
| 知识生成与构建 | `/docs-build` | 五视角实体 ID → per-entity `{ID}.md`、视角 README、`INDEX-GUIDE.md` 视角导航块；写前事实冲突门禁 |
| 知识生成与构建 | `/docs-tag` | 四层 `{NAME}-overview.md` 关键词：候选附录、表行 ✅、架构摘录；`--scan-dir` 默认同层 `knowledge/`。轻流程。见 [workflow.md](docs-tag/references/workflow.md) |
| 知识生成与构建 | `/docs-extract` | `--sources / --overview / --dry-run` → 非槽位源写四层 overview 第三列；写前事实冲突门禁 |
| 知识生成与构建 | `/docs-distill` | `--doc-dir` 为实际文档目录，知识层由 `--layer` / `KNOWLEDGE_TYPE` 确定；`--name` + 可选 `--dry-run` → 槽位上行全量写目标层 `overview` 第三列（不写 DISTILL-LOG）；写前事实冲突门禁 |
| 知识生成与构建 | `/docs-archive` | overview 表行 → 四层视角章节；写前事实冲突门禁；方案确认书=意图澄清 |
| 知识库维护 | `/docs-revise` | 术语/路径链式同步 + 定向纠错；语义变化走写前事实冲突门禁，纯排版记 NOT_APPLICABLE；烤干修订后走协议 simplify 遍；整篇结构交 `/docs-simplify` |
| 知识库维护 | `/docs-merge` | `<source> <target>`〔`--dry-run`〕→ 按目标 H2/H3 章节合入；新增确认、类似合并、冲突 grilling；源只读 |
| 知识库维护 | `/docs-simplify` | 金字塔结构 + 激进精简 + SSOT 去重引用；原则见 [modules/core/writing/contracts/simplify.md](../modules/core/writing/contracts/simplify.md) |
| 知识库维护 | `/docs-ontology` | schema 派生 + graph/query/trust 唯一权威；统一 `build/validate/search/entity/neighbors/path/stats/sparql`，严格 SQLite/FTS；默认 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；SPARQL 仅本地只读 SP2；不补写 INDEX-GUIDE/AGENTS |
| 需求交付 | `/sdx-domains` | → `company/domains/DOMAIN-MAP.md`、`DOMAIN-{BD-ID}.md` |
| 需求交付 | `/sdx-solution` | 解决方案库 `solutions/SOLUTION-*.md`（七章解决方案分析） |
| 需求交付 | `/sdx-analysis` | 系统/应用 `{DOC_DIR}/analysis/ANALYSIS-*.md`（七章需求分析） |
| 需求交付 | `/sdx-feature` | 系统/应用 `{DOC_DIR}/features/FEATURE-*.md`（六章功能特性） |
| 需求交付 | `/sdx-prd` | 基于已共识 FEATURE 当前 MVP → `PRD-*.md` |
| 需求交付 | `/sdx-architect` | 基于 PRD → `ASD-*.md`（§1–§3）；可选 `FUNCTION-*.md` 功能规约 |
| 需求交付 | `/sdx-design` | 基于 PRD + ASD/FUNCTION → `DSD-*.md`（实现在 §2）；上游 FUNCTION 落 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/` |
| 需求交付 | `/sdx-test` | 基于 PRD + DSD/ASD → `TDD-*.md`（策略/用例/数据/环境；不产出自动化代码） |
| 联邦协作 | `/docs-link` | `--link`/`--unlink` 登记；`--check` 全量或单项只读检查；`--repair --target` 单槽位修复；真写先预览，详见 [SKILL.md](docs-link/SKILL.md)；轻流程 |

## 使用说明

- 由 Agent 按对应 `SKILL.md` 执行并落盘。
- **`git commit` / `git push`**：须 [git.md](../modules/core/engineering/contracts/git.md)「提交前用户确认」；步骤中「Commit」= 确认后再提交。
- 装机脚本在 `agent/skills/docs-install/scripts/`、`agent/skills/agent-install/scripts/`；仓根 `bootstrap.sh` 编排双轨；共享 Bash 真源 ∈ `modules/core/foundation/scripts/`（安装树物化为 `scripts/`）。
- 索引类产物路径以约定为准（`INDEX-GUIDE.md`、`{DOC_DIR}/INDEX-GUIDE.md` 增量锚点注释）；变更溯源用 `git log` / `git diff`。
