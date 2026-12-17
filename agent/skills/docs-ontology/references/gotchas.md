# docs-ontology 症状与处置

| 症状 | 检查 | 处置 |
| --- | --- | --- |
| `AttributeError: module 'pyparsing' has no attribute 'DelimitedList'` | `python3 -c "import pyparsing; print(pyparsing.__version__)"` | 跑 `bash scripts/install-deps.sh`（固定 `pyparsing==2.4.7`） |
| `ModuleNotFoundError` / `DEPENDENCY_MISSING` | 导入 `rdflib` / `pyshacl` / `owlrl` / `pyparsing` / `yaml` | 运行 `install-deps.sh`；统一 CLI 必须先停止并退出 `2`。带 `--json` 时输出六键 JSON `status=NOT_RUN`、`errors[0].code=DEPENDENCY_MISSING`；无 `--json` 时输出简短文本错误，不得 traceback/ImportError |
| `schema.json` 缺失或自校验失败 | `agent/modules/knowledge/ontology/model/schemas/schema.json` 是否存在且符合 `schema.schema.json` | 修正 schema；不得回退到 Markdown 内嵌 JSON 块 |
| `conforms=True` 但明显该违规 | shapes 是否有 `sh:targetClass`；ABox 是否含该边 | 检查 generate 的 `--perspective` 与 ABox 种子 |
| 本不该校验的视角报错 | 该视角 NodeShape 是否仍带 `sh:targetClass` | 用 `--perspective data` 重新生成 |
| `sh:class ak:BSD-L1` 落空 | vocabulary 是否声明 BSD-L1/2/3 子类 | 重新 generate；确认 `levels` 建模 |
| `ENT` 报 `NotConstraintComponent` | 实体关系段是否写 `implemented_by`（跨层） | 删该行或按业务确认；TBL 单侧 `implements_to` 回指 |
| 一元/多元基数未拦截 | cardinality 是否已译入 shapes | 已译：`sh:maxCount 1`（one_to_one/exactly_one）；one_to_many 不设上限 |
| 元级禁则未拦截 | `no_cross_layer_writeback` 已 SPARQL；`upper_no_lower_entity` 文本层 | 前者看 `ak:NoCrossLayerWritebackShape`；后者靠 federation 引用规则 |
| `知识索引不存在` / 查询 `NOT_FOUND` | 默认 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3` 是否已由 `build` 生成 | 先执行 `knowledge_ontology.py build`；查询期不得回退扫描 Markdown |
| 查询返回 `AMBIGUOUS` | 输入是否命中多个 `node_key` / `id` / 兼容 `id` | 改用 `id` 或 `node_key`；不得默认取第一个候选 |
| 兼容 `id` 查询 `NOT_FOUND` | 是否已关闭兼容模式，或短 ID 跨宿主重复 | 提供 `id` / `node_key`；迁移期启用兼容时才查 `id` |
| 查询返回 `UNVERIFIED` | 目标是否只在 federation / inferred 图、本地元数据或来源缺失 | 补建并核实联邦目标；不得写死为 `PASS` |
| FTS 两字短词无命中 | 当前 tokenizer 是否为 trigram | 使用至少 3 个字符的连续检索词；不得以 `LIKE` 静默回退 |
| `neighbors` / `path` 用法错误 | `--depth` 是否 `1..3`，direction 是否 `in/out/both` | 修正参数；用法错误退出 `3` |
| `search --limit 0` 或负数 | limit 是否正整数 | 返回 `UNSUPPORTED`/退出 `3`；不得把空结果伪装成 `PASS` |
| 失败 JSON 的 `query` 为空 | 是否绕过 `_query_args` 组装错误 envelope | 保留 identity/text/source/target/depth/limit/db_path 等已解析字段 |
| 邻域/路径 JSON 只有节点 | 是否直接序列化对象属性而绕过 structured `results` | 使用 `results[0].nodes/edges`；路径再含 `path/max_depth/forward/cycle_safe` |
| 非 JSON 邻域/路径只有 PASS | text renderer 是否只识别普通实体行 | 渲染结构化摘要：neighbors 含 depth/direction/nodes/edges；path 含 found/path/max_depth/forward/cycle_safe；每条边再列 provenance 的来源路径与行号 |
| JSON 键或顺序漂移 | 是否绕过 `emit_json` 手写 JSON | 统一经 `ontology.formatting.emit_json` 输出六键 envelope |
| 查询结果尝试写 INDEX-GUIDE/AGENTS | 是否误用 docs-ontology 维护文档入口 | 禁止补写；交 docs-indexing/docs-agent 等相应技能 |
| SPARQL 返回 `UNSUPPORTED` | 是否使用 `FILTER`、`OPTIONAL`、`UNION`、`MINUS`、`FROM`、属性路径、聚合、`SERVICE`、`UPDATE`、Graph Store Protocol、`OFFSET`、`BIND`、`DISTINCT`、`REDUCED`、`VALUES`、`ORDER EXPRESSION` 或子查询（`SUBQUERY`） | 改用 SP2 允许的 BGP、`SELECT` / `ASK` / `CONSTRUCT`、`GRAPH`、`ORDER` / `LIMIT`；不得降级执行 |
| SPARQL 超限或超时 | 是否超过 `max_rows=1000`、`max_scan=100000`、`timeout_seconds=5` | 缩小查询范围或显式 `LIMIT`；超限返回 `UNSUPPORTED`/退出 `3`，不得输出部分结果 |
| SPARQL 未执行却报 `NOT_FOUND` | 是否先加载数据库再检查能力 | 先解析并拒绝不支持能力，再加载 Dataset；缺库仅在支持查询时返回 `NOT_FOUND` |
