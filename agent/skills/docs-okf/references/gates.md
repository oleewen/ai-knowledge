# docs-okf 推进协议（binding，legacy 兼容窗口）

> **冻结状态**：本协议仅约束 legacy/reference `docs-okf`。新权威为 [docs-ontology](../../docs-ontology/SKILL.md)。只允许安全、缺陷、阻塞修复与兼容性抽取；禁止新功能。

轻流程自有 workflow：无单元循环、无强制 `C/M/G/S/F` / grilling。参数收口后执行；失败即停。误用见 [anti-patterns.md](anti-patterns.md)。

## 执行前

- 收口目标工程、模式（legacy `refresh` / `validate` / `build` / 查询）及可选 `--knowledge`；已明确不重问。任何新能力需求转 docs-ontology，不在本技能实现。
- 读取目标工程 `.docsconfig`；无效或缺键 → 停，不猜路径、不回退仓库内 `agent/`。
- 不支持 `BUNDLE`、`DOCS_DIR` 等环境变量覆盖。
- `KNOWLEDGE_TYPE=meta`：knowledge 末级目录必须是 `application`、`system`、`solution` 或 `company`；必须显式传 `--knowledge`，不要求 `--layer`。
- 索引固定写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`，目录被 Git 忽略。
- build 用户入口是 `okf-build.sh`；内部 `okf-index build` 只写 SQLite，不更新外部契约块。
- build 前须有目标层 `INDEX-GUIDE.md`、其“索引边界”段和实体导航块（`### 3.2` 或 `docs-build` 标记）。
- `INDEX-GUIDE` 的 `okf:begin/end` 与根 `AGENTS.md` 的 `docs-okf:agents:begin/end` 只由 docs-okf 标记块维护；不重写整份文件。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| `.docsconfig` 缺失/不可解析/缺键 | 停；config 用 docs-install；缺 `KNOWLEDGE_TYPE` 勿重装 knowledge |
| knowledge 缺失、绝对、越出仓库，或 meta 末级目录非合法层 | 停；不写盘 |
| 技能 scripts 目录不存在 | 停；核对目标路径与安装软链 |
| 任一步非零退出 / 校验 ERROR | 停流水线；保留诊断与已写 frontmatter；ERROR 不得降为 WARN 后继续 |
| 缺 `INDEX-GUIDE.md` 或“索引边界”段 | 硬停；转 docs-indexing，本技能不补造 |
| 缺实体导航块（`### 3.2` 或 `docs-build:entity-index` 标记） | 硬停；转 docs-build，本技能不补造 |
| `okf` 或 `docs-okf:agents` 标记残缺、重复或跨段 | 不覆盖；`okf` 硬停，AGENTS 记 WARN 并跳过 |
| 实体台账与 OKF 本地实体 ID 不一致 | 记 WARN；状态块写 WARN，不阻断 build |
| `AGENTS.md` 缺失或为软链 | 记 WARN 并跳过；摘要明确“索引成功，AGENTS 未同步” |
| 官方 validator error | 阻断；不得降为 warning |
| 构建中断 / 临时库写失败 / 原子替换失败 | 旧索引必须仍可查询 |
| 要求生成 bundle、`index.md`、`log.md`、bundle 元数据或 `viz.html` | 停；本技能不生成这些产物 |

## 写后

摘要列 knowledge 路径、frontmatter 写入、本地/官方校验结果、索引路径、`INDEX-GUIDE` 佐证状态、实体台账差异和 AGENTS 同步状态；未执行检查明确标注。build 成功但 AGENTS 未同步时，不得写成“契约已同步”。报告不得输出事实状态或 `facts.review`；事实真实性由写前冲突门禁负责。dry-run 标「仅预览」。
