# okf-index 参数

> CLI / 会话参数 SSOT。主线见 [workflow.md](workflow.md)；授权见 [gates.md](gates.md)。

## 命令

`build` / `search` / `entity` / `neighbors` / `path` / `stats` / `validate`。命令职责见 [共享索引规范 §9](../../../semantics/schema/okf-index.md#9-cli-命令契约)。

## 选项

| 参数 | 规则 |
| --- | --- |
| `--repo` | 全部命令；`.docsconfig` 所在仓库根，默认当前目录 |
| `--doc-dir` | 全部命令；知识库根 `{DOC_DIR}`，相对仓库根。元库必须显式指定 |
| `--layer` | 全部命令；逻辑层。元库必须显式指定，单层库须与 `KNOWLEDGE_TYPE` 一致 |
| `--json` | 全部命令；输出一个稳定 JSON 对象，STDOUT 不含 ANSI 控制码 |
| `--limit` | 查询子命令接受；实际用于 `search`，默认 10 |
| `--full` | 查询子命令接受；实际用于 `search`，返回完整正文而非约 160 字片段 |
| `--depth` | 查询子命令接受；实际用于 `neighbors` / `path`，范围 1–3，默认 1 |
| `--direction` | 查询子命令接受；实际用于 `neighbors`，取 `in` / `out` / `both`，默认 `both` |
| `--type` | 查询子命令接受；实际用于 `search` 的文档 `type` 过滤 |
| `--tag` | 查询子命令接受；实际用于 `search` 的 tag 过滤 |
| `--official-validator` | 仅 `validate`；官方 OKF validator 路径 |

查询子命令为 `search` / `entity` / `neighbors` / `path`。CLI 当前共享暴露查询参数；未列作“实际用于”的选项不改变该命令结果，按上表操作。

CLI 用 Python 入口，不依赖 `/bin/bash` 3.2；`docs-okf` 校验需要 Bash 5+。
