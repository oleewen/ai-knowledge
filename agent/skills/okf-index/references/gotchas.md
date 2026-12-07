# okf-index 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；门禁见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 中文 2 字查询不命中 | trigram 外回退 LIKE，勿只依赖 FTS |
| 同局部 `id` 出现在不同路径被覆盖 | 主键用 `layer:path`，不以 `id` 覆盖节点 |
| 未核实身份被隐藏 | `identity_status=UNVERIFIED` 仍展示节点与关系 |
| 普通 README/章节被误报为九字段实体 | 按 `type`/九字段判型，非 concept 不进实体图 |
| 官方 validator 缺失却宣称通过 | 报 `NOT_RUN`，不静默宣称通过 |
| 构建中断后旧索引不可查 | 临时库 + 原子替换；失败保留旧索引 |
| 普通文档 trust 冒充实体 trust | 仅实体输出 trust；普通文档不标实体分 |
| 参数文档仍写 `--hop` 或方向默认 `out` | 以 CLI help / 测试为准，改为 `--depth` 与默认 `both` |
