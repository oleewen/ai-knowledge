# knowledge/ontology/model

知识本体 **v2 机器规则**发布单元。目录相对本模块根。

| 路径 | 职责 |
| --- | --- |
| [schemas/schema.json](schemas/schema.json) | v2 实体类型、关系、约束（机器真源） |
| [schemas/schema.schema.json](schemas/schema.schema.json) | 结构校验 Schema |
| [templates/schema-template.json](templates/schema-template.json) | 领域初始化模板 |
| [src/loader.py](src/loader.py) | `load_model(path, expected_sha256)` 原始字节核对 |
| [generated/](generated/) | 可重建派生产物（capabilities、profile 等） |

权威说明见 [agent/DESIGN.md](../../../../DESIGN.md)「Knowledge · ontology/model」。  
v1 历史夹具见 [dev/migrations/ontology-v1/fixtures](../../../../dev/migrations/ontology-v1/fixtures)。

消费方应通过本模块路径或 `load_model` 读取；不要再把 `agent/ontology/` 当元库真源。
