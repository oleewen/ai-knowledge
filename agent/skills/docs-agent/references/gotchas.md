# docs-agent 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；停点见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 仓库根与 DOC_DIR 都找不到 Index | 停转 `/docs-indexing`；不猜结构 — [execution-spec](execution-spec.md) |
| `validate-guide.sh` 报错/警告 | 核 AGENTS 首条 Index 链与实际路径；受众/链接/重复度未过则不宣称收敛 |
| `update` 后有效正文丢失 | 应为合并而非全量抹除；覆盖边界不清时回 gates 停问 |
| both 时第二文件已写但第一未收敛 | 违反单单元；回滚意图并停等用户推进 |
| 仓库路径与文档目录 Index 冲突 | 仓库根优先；命中即停 — [execution-spec](execution-spec.md) |
| AGENTS 塞满命令手册 / README 无 Quick start | 按 [three-file-spec](three-file-spec.md) 改写；烤干受众维不过不收敛 |
