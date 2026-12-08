# docs-okf 路径解析

细则见 [layouts/knowledge/okf-paths.md](../../../layouts/knowledge/okf-paths.md)。

## 优先级

```text
--docs-dir > .docsconfig DOC_DIR
```

不支持 `BUNDLE`、`DOCS_DIR` 等环境变量覆盖。

## 约束

- `--docs-dir` 必须非空、相对仓库根，不能使用 `~`、`..` 或绝对路径。
- docs-dir 解析后的真实路径必须在仓库内，且不能是仓库根。
- 脚本树始终取 `{DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts`，不随覆盖 docs-dir 改变。
- `KNOWLEDGE_TYPE=meta`：docs-dir 末级目录必须是 `application`、`system`、`solution` 或 `company`；不传 `--layer`。
- 非 meta：逻辑层取 `.docsconfig` 的 `KNOWLEDGE_TYPE`。
- 缺 `.docsconfig`、`KNOWLEDGE_TYPE` 或 `AGENT_DIR` 时硬停；不猜路径，不回退仓库内 `agent/`。
