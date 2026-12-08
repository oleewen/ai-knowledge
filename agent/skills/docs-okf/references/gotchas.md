# docs-okf 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；门禁见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 配置无效却猜到了 application/agent | 禁止回退；按 path-resolution 硬停 |
| meta 只设了 `DOC_DIR=docs` | 末级目录不是合法层；改用 `company` / `system` / `solution` / `application`，或显式 `--docs-dir company` |
| 把 `BUNDLE` 当覆盖变量 | 已移除；只使用 `--docs-dir`，默认取 `.docsconfig` 的 `DOC_DIR` |
| dry-run 当校验通过 | dry-run 只打印命令，不证明校验通过 |
| ERROR 被当 WARN 续跑 | 校验 ERROR 阻断；仅已证实治理元数据格式误报可转人工补核 |
| 缺 INDEX-GUIDE / 缺实体导航块仍硬补 | 分别转 docs-indexing / docs-build |
| 中文 2 字查询不命中 | trigram 外回退 LIKE，勿只依赖 FTS |
| 同局部 `id` 出现在不同路径被覆盖 | 主键用 `layer:path`，不以 `id` 覆盖节点 |
| 未核实身份被隐藏 | `identity_status=UNVERIFIED` 仍展示节点与关系 |
| 官方 validator 缺失却宣称通过 | 报 `NOT_RUN`，不静默宣称通过 |
| 构建中断后旧索引不可查 | 临时库 + 原子替换；失败保留旧索引 |
| 旧 bundle 仍有目录入口专用文件或可视化产物 | 按普通保留文件处理，不生成、不刷新、不做产物一致性校验 |
| 扫进 `.superpowers/` 或历史 superpowers 子树 | 会话路径契约排除；显式指定被排除目标亦停 |
