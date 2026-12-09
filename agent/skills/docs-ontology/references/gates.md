# docs-ontology 推进协议（binding）

轻流程自有 workflow：无单元循环、无强制 `C/M/G/S/F`。参数收口后执行；失败即停。误用见 [gotchas.md](gotchas.md)。

## 执行前

- 确认工作目录是本仓根（含 `agent/semantics/`）。
- 读取 4 个 SSOT；缺文件或 `<!-- ai-knowledge:schema:* -->` 标记块 → 停，不猜。
- 确认 Python 3 与 `rdflib` / `pyshacl` / `pyparsing==2.4.7` 可导入；缺依赖 → 停，按 [requirements.txt](../scripts/requirements.txt) 安装。
- 明确校验范围（单视角或全视角）；未指定即 `data`。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| SSOT 缺失或 schema 标记块缺失 | 停；不生成空 ontology |
| JSON 块解析失败 | 停；报文件与 tag，不跳过 |
| `rdflib` / `pyshacl` 导入失败 | 停；不手写校验替代 pyshacl |
| `pyparsing` 3.x 导致 `DelimitedList` 错误 | 停；固定 `pyparsing==2.4.7` |
| pyshacl `conforms=False` | 报告违例；不得降为 warning 或宣称通过 |
| 未覆盖视角 | 标 `NOT_RUN`；不得当作通过 |
| 元级禁则 | `no_cross_layer_writeback` 用 SHACL SPARQL；`upper_no_lower_entity` 未进 shapes，须标「文本层未覆盖」 |
| 要求 OWL 推理 / SPARQL / 第二事实源 | 停；明确不在本技能范围 |

## 写后

摘要列：生成产物路径、`--perspective` 范围、pyshacl `conforms`、违例清单、未覆盖视角与未纳入 shapes 的禁则。`generate` 只写 TBox，不写知识正文。dry-run 标「仅预览」。
