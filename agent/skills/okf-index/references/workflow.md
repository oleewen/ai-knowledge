# okf-index 工作流

主线：`build` → 查询或统计 → `validate` → 读取 trust 字段。命令职责见 [共享索引规范 §9](../../../semantics/schema/okf-index.md#9-cli-命令契约)；门禁见 [gates.md](gates.md)；选项见 [parameters.md](parameters.md)。

## build

扫描 `{DOC_DIR}` 下 Markdown，按文件分类写入 `{DOC_DIR}/.knowledge-index/knowledge.sqlite3`。全部可读 Markdown 进全文索引；仅九字段实体进实体图。

## 查询

- `search <词>`：按共享规范的固定排序返回全文与身份命中；1–2 字符查询回退 LIKE。
- `entity <身份>`：返回实体、trust 与入/出关系；歧义时停止猜测。
- `neighbors <身份>`：默认 1 跳、`both`，最大 3 跳。
- `path <起点> <终点>`：只沿正向显式边查找，最大 3 跳。
- `stats`：返回 documents / concepts / entities / edges 计数。

## validate

本地 `docs-okf` 与官方 OKF validator 双轨；任一 error 阻断。`W120` / `W125` 仅在无 error 时记作报告项；官方缺失不得宣称通过。

## trust

实体结果包含 `ai-knowledge/trust-v1` 的分数、标签、basis 与 official tier。公式唯一真源见 [共享索引规范 § trust-v1](../../../semantics/schema/okf-index.md#8-trust-v1)；本技能入口见 [trust-score.md](trust-score.md)。
