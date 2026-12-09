# docs-okf 推进协议（binding）

轻流程自有 workflow：无单元循环、无强制 `C/M/G/S/F` / grilling。参数收口后执行；失败即停。误用见 [anti-patterns.md](anti-patterns.md)。

## 执行前

- 收口目标工程、模式（`refresh` / `validate` / `build` / 查询）及可选 `--knowledge`；已明确不重问。
- 读取目标工程 `.docsconfig`；无效或缺键 → 停，不猜路径、不回退仓库内 `agent/`。
- 不支持 `BUNDLE`、`DOCS_DIR` 等环境变量覆盖。
- `KNOWLEDGE_TYPE=meta`：knowledge 末级目录必须是 `application`、`system`、`solution` 或 `company`；必须显式传 `--knowledge`，不要求 `--layer`。
- 索引固定写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`，目录被 Git 忽略。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| `.docsconfig` 缺失/不可解析/缺键 | 停；config 用 docs-install；缺 `KNOWLEDGE_TYPE` 勿重装 knowledge |
| knowledge 缺失、绝对、越出仓库，或 meta 末级目录非合法层 | 停；不写盘 |
| 技能 scripts 目录不存在 | 停；核对目标路径与安装软链 |
| 任一步非零退出 / 校验 ERROR | 停流水线；保留诊断与已写 frontmatter；ERROR 不得降为 WARN 后继续 |
| 缺 INDEX-GUIDE 地图骨架 | 转 docs-indexing；本技能不补造 |
| 缺实体导航 `docs-build:entity-index` 标记块 | 转 docs-build；本技能不补造 |
| 官方 validator error | 阻断；不得降为 warning |
| 构建中断 / 临时库写失败 / 原子替换失败 | 旧索引必须仍可查询 |
| 要求生成 bundle、`index.md`、`log.md`、bundle 元数据或 `viz.html` | 停；本技能不生成这些产物 |

## 写后

摘要列 knowledge 路径、frontmatter 写入、本地/官方校验结果、索引路径与未核实范围；未执行检查明确标注。报告不得输出事实状态或 `facts.review`；事实真实性由写前冲突门禁负责。dry-run 标「仅预览」。
