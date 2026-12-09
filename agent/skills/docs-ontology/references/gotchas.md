# docs-ontology 症状与处置

| 症状 | 检查 | 处置 |
| --- | --- | --- |
| `AttributeError: module 'pyparsing' has no attribute 'DelimitedList'` | `python3 -c "import pyparsing; print(pyparsing.__version__)"` | 跑 `bash scripts/install-deps.sh`（固定 `pyparsing==2.4.7`） |
| `ModuleNotFoundError: pyshacl` / `rdflib` | 导入测试 | 按 requirements.txt 安装 |
| `[FAIL] 未找到 schema 块 <tag>` | SSOT 是否有 `<!-- ai-knowledge:schema:<tag> -->` + ```json | 补块或修正 tag；不猜 |
| `conforms=True` 但明显该违规 | shapes 是否有 `sh:targetClass`；ABox 是否含该边 | 检查 generate 的 `--perspective` 与 ABox 种子 |
| 本不该校验的视角报错 | 该视角 NodeShape 是否仍带 `sh:targetClass` | 用 `--perspective data` 重新生成 |
| `sh:class ak:BSD-L1` 落空 | vocabulary 是否声明 BSD-L1/2/3 子类 | 重新 generate；确认 `levels` 建模 |
| `ENT` 报 `NotConstraintComponent` | 实体关系段是否写 `implemented_by`（跨层） | 删该行或按业务确认；TBL 单侧 `implements_to` 回指 |
| 一元/多元基数未拦截 | cardinality 是否已译入 shapes | 已译：`sh:maxCount 1`（one_to_one/exactly_one）；one_to_many 不设上限 |
| 元级禁则未拦截 | `no_cross_layer_writeback` 已 SPARQL；`upper_no_lower_entity` 文本层 | 前者看 `ak:NoCrossLayerWritebackShape`；后者靠 federation 引用规则 |
