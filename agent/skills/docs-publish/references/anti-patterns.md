# docs-publish 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 只改版本字段、不做发布流程 | 确认是否真发布；否则 [docs-revise](../../docs-revise/SKILL.md) |
| 用本技能做模板对齐/保正文升级 | [docs-upgrade](../../docs-upgrade/SKILL.md) |
| 用本技能精简或重组 Markdown | [docs-simplify](../../docs-simplify/SKILL.md) |
| 一般分支推送或普通 Git 提交套本技能 | 按项目 Git 约定，不套发布脚本 |
| 仅凭四层 version 相同认定消费库整库兼容 | 否；按 [docs-upgrade 兼容检查](../../docs-upgrade/references/workflow.md#兼容检查短) 分项报告 |
| 同版本没有其他文件变化也重复发布，或为同版本另建分支 | [同版本重发](workflow.md#1-预览)：须有已提交其他文件变化，并复用当前 `feature-yyyy.MM.dd` |
| 在其他技能复制发布点识别规则或改发布 subject | 发布提交是 upgrade 识别边界的依据；subject 格式见 [versioning](versioning.md#发布标记) |
