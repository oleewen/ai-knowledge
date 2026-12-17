# docs-install 推进协议（binding）

绑定 [CONVENTIONS 工程同步门禁](../../../modules/core/engineering/contracts/CONVENTIONS.md#artifact-gates) 与 [轻流程 C/M/S/F](../../../modules/core/collaboration/contracts/light-flow.md)；不进语义族意图澄清或 `G` 环。分流误用见 [anti-patterns.md](anti-patterns.md)。

## 授权单元

一单 = 一个 `--target` + 完整参数集。默认先预览，摘要确认后实跑；已有授权明确覆盖该预览/目标/参数集则沿用。`F` 只涵盖已确认的同类计划，不能扩展目标或覆盖权限。

预览摘要至少列：源、target、scope、type/mode（适用时）、`-r`、force、`.docsconfig` 写入位置、已有目标将如何处理。需要决策时给结论、推荐与数字选项。

## 特有风险（写前确认）

| 操作 | 写前确认 |
| --- | --- |
| knowledge 重装非空目标 | 备份并重置整个目标（含根级 `DESIGN.md`、整棵 `governance/`）；仅原位保留 `knowledge-links.yaml`；获明确覆盖授权后才带 `--force` |
| `-r` 创建缺失工程根 | 确认实际绝对路径；预览只展示创建计划 |
| config 重写 `.docsconfig` | 只写路径键与 `AGENT_*`；已有 `KNOWLEDGE_TYPE` 不保留 |
| 计划改变或预览失败 | 报告差异/原因；重新收口后再预览；禁止静默改参继续实跑 |

脚本拒绝非法参数、无效前置、源目标重叠；`--force` 不能越过这些检查。CLI 标志 ≠ 会话授权。

重装与创建工程根**只**接受显式 `--force`、`-r`；不读 `FORCE` / `CREATE_PROJECT_ROOT` 环境默认。旧自动化须迁到对应标志；技能只能按已有明确授权补入，不得为绕过拒绝自行加旗标。

## 失败边界

- 预览失败 → 停止并报告阻塞；不补建目标、不改文件来绕过。
- 实跑任一步失败 → 报告失败阶段、已写入范围、备份位置；修复原因后再决定重试。
- 路径改写/README 注记非零退出可能已有部分产物 → 保留事实与备份；不自动回滚、不把局部完成当整单成功。
- knowledge 文档根锁冲突或清单指纹变化 → 停止。不依赖 DOC_DIR 操作记录续办。

写后按 [workflow.md](workflow.md) 校核，再做 [受众 A/B](../../../modules/core/writing/contracts/audience.md)；全过可静默。完成后按轻流程等待下一动作。
