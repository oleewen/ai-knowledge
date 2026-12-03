# docs-upgrade 排障

症状 → 处置。误用假设见 [anti-patterns.md](anti-patterns.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 报缺失 `.docsconfig` | 先 `/docs-install` 或修好配置；升级不猜工程根 |
| 源解析因脏工作区停止 | 提交/清理 meta 工作区后再跑；传 `--ref` 也不能忽略脏状态 |
| `meta.dir` 与 `KNOWLEDGE_TYPE` 不一致 | 报告两者并停止；修登记或改用匹配的 `--meta-path` |
| 有版本号整树缺发布点 / 非祖先 | 不降级全量；核对元库发布历史与目标 `DESIGN.version` |
| 备份失败、目标未写 | 查 `.docs-init` 权限与磁盘；修复后重新预览，勿强行 apply |
| 路径类型冲突（文件↔目录） | 预览/实跑非零；先定迁移方案再预览，勿删本库目录或静默跳过 |
| scaffold 后 version 未变 | 预期：须整单成功 + 兼容门禁 + A/B 后才推进；见 [版本最后更新](workflow.md#版本范围与推进) |
| 重填后仍见裸 `agent/` 路径 | 路径收尾只在整树 apply；重填/指定模式后来写入可能仍保留——当前边界 |
| `--check-compat` 非零或 `can_advance_version` 非 true | 按报告补 assessment/未闭合面；不得用自动诊断退出零推进版本 |
| 指定路径漏 `meta-only` | 核对两侧并集与总览计数；须反向扫元库，见 [路径展开](parameters.md#指定路径展开) |
