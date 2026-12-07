# okf-index 推进协议（binding）

轻流程自有 workflow：无单元循环、无强制 `C/M/G/S/F` / grilling。参数收口后执行；失败即停。误用见 [anti-patterns.md](anti-patterns.md)。

## 执行前

- 收口 `{DOC_DIR}` 与可选 `--layer`；已明确不重问。
- 索引固定写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`；目录被 Git 忽略。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 官方 validator error | 阻断；不得降为 warning |
| 本地 `docs-okf` error | 阻断 |
| 构建中断 / 临时库写失败 / 原子替换失败 | 旧索引必须仍可查询 |
| 要求生成 bundle、`index.md`、`log.md`、bundle 元数据或 `viz.html` | 停；本技能不生成这些产物 |

## 写后

摘要列索引路径、实体数、查询结果与未核实身份；未执行检查明确标注。不生成 bundle 或目录入口专用产物。
