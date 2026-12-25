# ai-knowledge 协作指南

## 目标

维护知识库和 Agent 协作规范，让读者能从入口找到依据，让工具能继续解析索引和跨视角引用。只改任务涉及的内容。

通用协作规则沿用 `~/.codex/AGENTS.md`，冲突时以本仓契约为准。

## 按需查阅

先用 [INDEX-GUIDE.md](INDEX-GUIDE.md) 定位，再按 [README.md](README.md) 进入相关子域索引或规范。索引有[覆盖边界](INDEX-GUIDE.md#61-覆盖范围)，缺少落盘索引或未读原文时，相关结论标为「未核实」。

- **查知识**。从 [README.md](README.md) 和子域索引按 `type`、`tags` 筛选 OKF 概念，按需读取正文。
- **写文档**。按 [技能路由](agent/skills/routing.md) 区分语义族和轻流程。语义族遵循澄清、生成、烤干协议。写前授权与停点以[共享门禁](agent/modules/core/collaboration/contracts/gates.md)及对应技能的 `SKILL.md`、`references/gates.md` 为准。按 [Markdown 分类](agent/modules/core/writing/contracts/documents/markdown.md) 判定 A/B/C 后确定 `title`、H1 和 MD025 处理方式。
- **维护入口**。根入口只保留短链。目录和实体接口查索引，渐进披露查 README，命令查[技能清单](agent/skills/README.md)。

## 变更边界

- 写知识正文须遵守[事实与冲突门禁](agent/modules/knowledge/authoring/contracts/write-as-fact.md)。新增知识实体或 ADR 前先读[治理规范](agent/modules/knowledge/ontology/model/contracts/governance.md)。
- 保持 `knowledge` 实体 ID 稳定。确需变更 ID 时，同步更新所有视角的引用。
- 未变更相关约定，不得删改 `agent/modules/` 或 `agent/skills/` 的核心结构。不得引用不存在的 hook 或 `gate_common` 路径。
- 会话目录外不得引用 `.sdd/` 下的具体文件，详见[引用隔离规则](agent/modules/core/engineering/contracts/CONVENTIONS.md#superpowers-ref-isolation)。
- 新规则经确认后写入对应规范或本文件。未经用户明确确认不得 commit，技能中的提交步骤也适用。

## 完成标准

按[工具链与验证](INDEX-GUIDE.md#五工具链与验证)运行与改动相关的检查，报告结果、未通过项和阻塞原因。

- **导航**。改动前查找受影响的引用，改动后验证目标文件和锚点。根入口变更在仓库根运行 `bash agent/dev/tooling/tools/validate-guide.sh --root . --output both --strict`。
- **知识与索引**。确认跨视角引用仍能解析。索引增量锚点保留在各自的 `INDEX-GUIDE.md` 中，格式为 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
- **收尾**。烤干后仍未闭合的事项记入 [TODO-LIST.md](TODO-LIST.md)，变更历史由 Git 追溯。每个 task 标记 resolved 前，必须将其验收条件逐项核实并全部勾销为 `- [x]`；`claimed` 任务的 Comments 必须记录实现位置与验证结果。feature 完成或被取代时，在删除 worktree/分支前用 `python3 agent/dev/tooling/sdd-closeout.py check --require-complete --require-evidence` 确认全部闭环，再用 `archive <feature>` 将 `.sdd/feature-<feature>/` 整目录归档并更新会话功能索引。`check` 失败或有未完成 issue 时不得宣称完成或清理，须按未完成交接列出 frontier 与续跑命令；详见 [SDD 会话约定](agent/modules/core/collaboration/contracts/documents/sdd-convention.md#归档)。

## Agent skills

### Issue tracker

Superpowers、OpenSpec、Spec Kit 及其他 SDD 框架统一按功能使用 `.sdd/feature-<feature>/`，读写前先查 [SDD 会话约定](agent/modules/core/collaboration/contracts/documents/sdd-convention.md)。

### Domain docs

复用知识库术语表与四层 ADR 治理体系。详见 [领域文档约定](README.md#领域文档约定)。
