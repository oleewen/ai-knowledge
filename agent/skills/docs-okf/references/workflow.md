# docs-okf 工作流（legacy）

> **冻结状态（兼容窗口）**：`refresh` / `validate` / `build` / `search` / `entity` / `neighbors` / `path` / `stats` 均为 legacy。新权威为 [docs-ontology](../../docs-ontology/SKILL.md)；本技能仅允许安全、缺陷、阻塞修复与兼容性抽取，禁止新功能。

本技能只维护已有 bundle，并构建可重建的派生索引；不生成目录入口专用产物或可视化。

## 路径解析

先读取当前工程 `.docsconfig`。knowledge 默认取 `{DOC_DIR}/knowledge`，可用仓库相对的 `--knowledge` 覆盖为完整路径。脚本树固定为 `{DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts`，不随 `--knowledge` 改变。

`KNOWLEDGE_TYPE=meta` 时必须显式传 `--knowledge`，末级目录必须是四个合法逻辑层之一；不传 `--layer`。非 meta 时逻辑层取 `KNOWLEDGE_TYPE`。

## refresh

```bash
"$BASH" "$OKF_SCRIPTS/okf-refresh.sh" --knowledge docs/knowledge \
  ${CONSUMER_ROOT:+--consumer-root "$CONSUMER_ROOT"}
```

按序执行：

| 步骤 | 行为 |
| --- | --- |
| `inject_frontmatter.py` | 为 README、DESIGN、视角元数据等治理文档注入 frontmatter；已有 frontmatter、保留名和实体跳过 |
| `okf-validate.sh` | 运行本地统一结构、身份、关系、引用与联邦校验 |

`--dry-run` 只打印命令，不写盘、不证明校验通过。`refresh` 不自动构建 SQLite 索引。

## validate

```bash
"$OKF_SCRIPTS/okf-index" validate --knowledge docs/knowledge \
  ${CONSUMER_ROOT:+--consumer-root "$CONSUMER_ROOT"}
```

内部 `okf-index validate` 运行本地 `docs-okf` 校验和官方 OKF validator 双轨。本地失败阻断；官方缺失记为 `NOT_RUN`，不得宣称通过。需要只做本地检查时，由 refresh 内部调用 `okf-validate.sh`。

## build

用户入口是包装层：

```bash
"$OKF_SCRIPTS/okf-build.sh" --knowledge docs/knowledge
```

按序执行：

| 步骤 | 行为 |
| --- | --- |
| 1 | 扫描 knowledge 下 Markdown；全部可读文档进入全文索引，只有九字段实体进入实体图 |
| 2 | 原子写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3` 与 `.gitignore` |
| 3 | 检查目标层 `INDEX-GUIDE.md` 是否存在“索引边界”段和实体导航块 |
| 4 | 对照各视角 `README.md` 实体台账与本地 OKF 实体 ID；差异记 WARN |
| 5 | 在 `INDEX-GUIDE.md` 的“索引边界”段维护 `<!-- okf:begin -->` 佐证块 |
| 6 | 在根 `AGENTS.md` 的“工作约定”段中，紧随 `OKF RAG` 条目维护 `<!-- docs-okf:agents:begin -->` 优先规则块 |

`INDEX-GUIDE.md` 是目录与所有权主地图；`okf` 状态块是派生索引佐证；Markdown 是事实源。缺 `INDEX-GUIDE.md`、索引边界段或实体导航块时硬停。实体台账差异只报 WARN，不阻断 build。

`AGENTS.md` 缺失、标记残缺或重复时只报 WARN 并跳过；摘要须明确“索引成功，AGENTS 未同步”。`okf-index build` 仍是内部纯 SQLite 入口，不执行本节的佐证块和 AGENTS 同步。

## 查询

- `search <词>`：固定排序返回全文与身份命中；1–2 字符查询回退参数化 LIKE。
- `entity <身份>`：返回实体、关系与 trust；歧义时停止猜测。
- `neighbors <身份>`：默认 1 跳、`both`，最大 3 跳。
- `path <起点> <终点>`：只沿正向显式边查找，最大 3 跳。
- `stats`：返回 documents / concepts / entities / edges 计数。

## trust

实体结果包含 `ai-knowledge/trust-v2` 的分数、标签、basis 与 official tier。公式实现统一由 `agent/scripts/tools/knowledge_validation/trust_v2.py` 提供，`okf_index/trust.py` 只做兼容重导出；语义真源见 [共享索引规范 § trust-v2](../../../semantics/schema/okf-index.md#8-trust-v2)。

安装约束：`okf_index/trust.py` 在导入期硬依赖共享工具树 `agent/scripts/tools/knowledge_validation/trust_v2.py`。单独安装 docs-okf 而不同步共享工具树会在导入期抛出带诊断的 `ImportError`（含所需共享树路径与公式名），不得静默降级或回退到旧公式。
