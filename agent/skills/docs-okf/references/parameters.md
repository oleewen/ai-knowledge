# docs-okf 参数（legacy）

> CLI / 会话参数 SSOT。主线见 [workflow.md](workflow.md)；授权见 [gates.md](gates.md)。
>
> **冻结状态（兼容窗口）**：本技能为 legacy/reference，新权威为 [docs-ontology](../../docs-ontology/SKILL.md)。只允许安全、缺陷、阻塞修复与兼容性抽取；禁止新功能。以下对外模式全部为 legacy。

## 模式与内部命令

对外模式（全部 legacy）：`refresh` / `validate` / `build` / `search` / `entity` / `neighbors` / `path` / `stats`。

对外 build 入口：`scripts/okf-build.sh`，负责 SQLite 构建、`INDEX-GUIDE` 佐证块和根 `AGENTS.md` 优先规则块。内部入口：`scripts/okf-index`，只负责 SQLite、查询、validate 与 trust；不是独立 Skill，也不创建 `/okf-index` 命令。直接执行 `okf-index build` 不会同步外部契约块。

## 选项

| 参数 | 规则 |
| --- | --- |
| `--repo` | 索引命令；`.docsconfig` 所在仓库根，默认当前目录 |
| `--knowledge` | 知识库目录；默认 `{DOC_DIR}/knowledge`，也可传仓库相对完整路径 |
| `--json` | 输出一个稳定 JSON 对象，STDOUT 不含 ANSI 控制码 |
| `--limit` | `search`；默认 10 |
| `--full` | `search`；返回完整正文而非约 160 字片段 |
| `--depth` | `neighbors` / `path`；范围 1–3，默认 1 |
| `--direction` | `neighbors`；取 `in` / `out` / `both`，默认 `both` |
| `--type` | `search`；按文档 `type` 过滤 |
| `--tag` | `search`；按 tag 过滤 |
| `--official-validator` | 仅 `validate`；官方 OKF validator 路径 |
| `--consumer-root` | `refresh` / `validate` 的本地校验；可重复，追加消费声明扫描根 |
| `--dry-run` | 仅 `refresh`；只打印命令，不写盘 |

`--doc-dir`、`--bundle`、`--layer` 不作为公开参数；旧 `--docs-dir` 已移除，传入会报未知参数。内部共享校验函数可能接受 `layer`，但由 knowledge 或 `KNOWLEDGE_TYPE` 解析。

CLI 用 Python 入口；本地 docs-okf 校验需要 Bash 5+。索引产物固定为 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。
