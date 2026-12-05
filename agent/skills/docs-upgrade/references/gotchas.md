# docs-upgrade 排障

症状 → 处置。误用假设见 [anti-patterns.md](anti-patterns.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 报缺失 `.docsconfig` | 先 `/docs-install` 或修好配置；升级不猜工程根 |
| 有 origin 但 fetch main 失败 | 停止；不要回退陈旧本地 main；检查网络与 origin |
| `--ref` 报错 | 预期；升级固定 main，改用 `--version` 选择发布版本 |
| 元库工作区有未提交改动 | 预期可继续；警告后只读发布 commit，脏文件不进入来源 |
| `meta.dir` 与 `KNOWLEDGE_TYPE` 不一致 | 报告两者并停止；修登记或改用匹配的 `--meta-path` |
| 找不到当前/目标发布提交 | 检查 main 的 `docs-publish: version` 提交；增量缺当前基线不降级全量 |
| 目标版本低于当前版本 | 停止；不支持降级 |
| 增量无差异 | 报告无操作；可选全量修复，不自动切换 |
| 多内容批次但未传 `--batch` | 按预览列出 `root` / `dir:<顶层>` 后显式选择 |
| 某批失败 | 停止剩余批次；保留已完成写入，修复后从失败批继续；不推进版本 |
| 备份失败、目标未写 | 查 `.docs-init` 权限与磁盘；修复后重新预览 |
| 路径类型冲突（文件↔目录） | 预览/实跑非零；先定迁移方案再预览 |
| scaffold 后 version 未变 | 预期；全部批次 + 兼容门禁 + A/B 后才推进 |
| 重填后仍见裸 `agent/` 路径 | 在 `global` 批统一全树改写；内容批不提前改写 |
| `--check-compat` 非零或 `can_advance_version` 非 true | 按报告补 assessment/未闭合面；不得用自动诊断退出零推进版本 |
| `实体样例对齐` 为空但真实体不合规 | 增量下先核对样例结构签名是否变化；全量下检查目标快照 |
| `实体迁移阻断` 出现 ID/title/YAML/候选歧义 | 保留原文；修身份、标题或样例命名后重新预览 |
| 已有 `source.txt` 但真实体未变 | 预期：脚本只交接映射。Agent 须按 Profile 迁移规则写盘 |
