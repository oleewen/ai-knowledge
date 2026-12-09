# docs-ontology 主线

轻流程：参数收口后执行 `generate` / `validate`，失败即停。无单元循环、无 grilling、无强制 `C/M/G/S/F`。

## 输入

| 项 | 来源 | 缺省 |
| --- | --- | --- |
| 4 个 SSOT | `agent/semantics/governance/glossary.md`、`agent/semantics/schema/relations.md`、`agent/semantics/governance/governance.md`、`agent/semantics/schema/perspective-meta.md` | 固定；缺任一即停 |
| 视角范围 | `--perspective {business,product,application,data,technical}` | 缺省全量（所有 NodeShape 都发 `targetClass`） |
| 实体根 | `{company,solution,system,application}/knowledge/**` | 固定 |

## 触发模型

| 场景 | 动作 |
| --- | --- |
| `docs-publish` §4 / `docs-upgrade` §6 完成 | 唤起 `generate`（warn-only） |
| `docs-build` §7 终检 | 唤起 `validate`（warn-only） |
| 兜底（提交前 / 未来 CI） | `validate-ontology.sh`（逐视角 generate→validate，fail-closed） |

`generate` 把 4 个 SSOT 的内容 sha256 写入 `shapes.ttl` 头注释与 `ak:sourceHash` 三元组；`validate` 比对，不一致判 `stale → FAIL`。常规挂载失败只告警；严格阻断只在 `validate-ontology.sh`。

## 0. 安装依赖

```bash
bash agent/skills/docs-ontology/scripts/install-deps.sh
```

幂等；安装 `rdflib==7.6.0` / `pyshacl==0.40.2` / `pyparsing==2.4.7` / `PyYAML`。

## 1. generate

```bash
python3 agent/skills/docs-ontology/scripts/generate.py --perspective data
```

- 解析每个 SSOT 的 `<!-- ai-knowledge:schema:<tag> -->` + 紧随的 ```json 块。
- `vocabulary.ttl`：31 类（`rdfs:Class`，含 BSD-L1/2/3 子类）、6 组动词（`rdf:Property` + `ak:reverse`）、5 视角、4 层。
- `shapes.ttl`：每个实体类一个 `sh:NodeShape`；required → `sh:minCount 1`；`→Target` → `sh:class`；`forbidden` → `sh:not`。
- `--perspective` 只给该视角类加 `sh:targetClass`；其余类仍可被 `sh:class` 引用但无 `targetClass`。

产物固定写入 `agent/semantics/schema/ontology/`（跟踪）；不写 `{DOC_DIR}/.knowledge-index/`。

`generate` 同时写入 `# source-hash: <sha256>` 头注释与 `ak:sourceHash`，供 `validate` 判定新鲜度。

## 2. validate

```bash
python3 agent/skills/docs-ontology/scripts/validate.py
```

- 扫描四层 `knowledge/**` 实体文件，读 frontmatter（9 字段）与「关系 / 跨视角」段。
- 以 `SLICE_PERSPECTIVE=data` 为种子建 ABox：data 实体递归、关系目标仅定型不展开。
- pyshacl 以 `shapes.ttl` 校验；输出 `conforms` 与违例（Focus Node / Source Shape / Message）。
- 未覆盖视角不参与校验，记 `NOT_RUN`。
- 先比对 `ak:sourceHash` 与 4 SSOT 当前 sha256；不一致 → `stale → FAIL`，提示先跑 `generate`。
- `--perspective` 只校验该视角：即使 `shapes.ttl` 是全量，也会在内存中移除其他视角的 `sh:targetClass`。

## 3. 分阶段扩展

| 阶段 | 范围 |
| --- | --- |
| 已完成 | 全五视角（business/product/application/technical/data） |
| 二期 | business / product / application / technical 逐个放开 `--perspective` |
| 已完成 | cardinality → `sh:maxCount`；`no_cross_layer_writeback` → SHACL SPARQL；`upper_no_lower_entity` 留文本层 |

## 退出码

`generate`：0 成功，非零即解析/写盘失败。`validate`：0 `conforms`，1 有违例，非零并保留报告。
