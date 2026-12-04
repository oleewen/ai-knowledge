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
| `实体样例对齐` 为空但真实体不合规 | 版本增量下先核对样例结构签名是否变化；指定路径须显式指向真实体或其目录，并检查同父目录样例 |
| `实体迁移阻断` 出现 ID/title/YAML/候选歧义 | 保留原文；修身份、标题或样例命名后重新预览。不得强写或丢弃扩展字段 |
| 已有 `source.txt` 但真实体未变 | 预期：脚本只交接映射。Agent 须按 [Profile 迁移](merge-rules.md#51-实体-profile-迁移agent) 写盘 |
