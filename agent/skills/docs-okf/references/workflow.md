# docs-okf 工作流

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

```bash
"$OKF_SCRIPTS/okf-index" build --knowledge docs/knowledge
```

扫描 knowledge 下 Markdown，全部可读文档进入全文索引；只有九字段实体进入实体图。固定写入：

```text
{DOC_DIR}/.knowledge-index/knowledge.sqlite3
{DOC_DIR}/.knowledge-index/.gitignore
```

先写临时库，校验必需表和文档数后原子替换；失败保留旧索引。

## 查询

- `search <词>`：固定排序返回全文与身份命中；1–2 字符查询回退参数化 LIKE。
- `entity <身份>`：返回实体、关系与 trust；歧义时停止猜测。
- `neighbors <身份>`：默认 1 跳、`both`，最大 3 跳。
- `path <起点> <终点>`：只沿正向显式边查找，最大 3 跳。
- `stats`：返回 documents / concepts / entities / edges 计数。

## trust

实体结果包含 `ai-knowledge/trust-v2` 的分数、标签、basis 与 official tier。公式唯一真源见 [共享索引规范 § trust-v2](../../../semantics/schema/okf-index.md#8-trust-v2)。
