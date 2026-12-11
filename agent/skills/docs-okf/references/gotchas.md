# docs-okf 排障（legacy）

> **冻结状态（兼容窗口）**：本技能为 legacy/reference，新权威为 [docs-ontology](../../docs-ontology/SKILL.md)。只允许安全、缺陷、阻塞修复与兼容性抽取；禁止新功能。

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；门禁见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 配置无效却猜到了 application/agent | 禁止回退；按 path-resolution 硬停 |
| meta 只设了 `DOC_DIR=docs` | 默认 `docs/knowledge` 末级目录不是合法层；显式传 `--knowledge docs/knowledge/company` 等层目录 |
| 把 `BUNDLE` 当覆盖变量 | 已移除；只使用 `--knowledge`，默认取 `{DOC_DIR}/knowledge` |
| dry-run 当校验通过 | dry-run 只打印命令，不证明校验通过 |
| ERROR 被当 WARN 续跑 | 校验 ERROR 阻断；仅已证实治理元数据格式误报可转人工补核 |
| 缺 INDEX-GUIDE / 缺实体导航块仍硬补 | 分别转 docs-indexing / docs-build |
| 中文 2 字查询不命中 | trigram 外回退 LIKE，勿只依赖 FTS |
| 同局部 `id` 出现在不同路径被覆盖 | 主键用 `layer:path`，不以 `id` 覆盖节点 |
| 未核实身份被隐藏 | `identity_status=UNVERIFIED` 仍展示节点与关系 |
| 官方 validator 缺失却宣称通过 | 报 `NOT_RUN`，不静默宣称通过 |
| `okf-index build` 成功但 AGENTS 未更新 | 用 `okf-build.sh`；内部 `okf-index build` 只写 SQLite |
| `okf` 块缺失或标记异常 | 用 `okf-build.sh` 幂等维护；残缺或重复不覆盖 |
| 实体台账与 OKF ID 不一致 | 看 WARN 的 missing / extra；修 README 台账或 knowledge 实体，不让 build 猜 |
| 构建中断后旧索引不可查 | 临时库 + 原子替换；失败保留旧索引 |
| 旧 bundle 仍有目录入口专用文件或可视化产物 | 按普通保留文件处理，不生成、不刷新、不做产物一致性校验 |
| 扫进 `.superpowers/` 或历史 superpowers 子树 | 会话路径契约排除；显式指定被排除目标亦停 |
| 导入 `okf_index.trust` 抛 `ImportError` | docs-okf 硬依赖共享工具树 `agent/scripts/tools/knowledge_validation/trust_v2.py`；安装时必须同步共享树，不得回退旧公式 |
