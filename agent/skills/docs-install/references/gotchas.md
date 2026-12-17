# docs-install 排障

症状 → 处置。分流误用见 [anti-patterns.md](anti-patterns.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 已安装技能找不到模板源 | knowledge 传 `--meta <元库根>`；config 无需模板。共享依赖缺失则用完整 Agent 树 |
| 提示工程根不存在 | 核实路径与 `-r` 授权后重新预览；勿为完成 dry-run 手动创建目标 |
| `WORK_SPACE` 缺失、旧建联路径或越界 | 查 Agent 树 `configs` 与所属库配置，按 [路径契约](../../../modules/knowledge/ontology/model/contracts/governance.md) 处理 |
| `AGENT_ROOT` 指向实体树 | 改为父目录 + `AGENT_DIR`；探测规则见 [workflow.md](workflow.md#执行前) |
| 旧环境变量不再启用重装/建目录 | `FORCE`、`CREATE_PROJECT_ROOT` 已停用；迁为 `--force`、`-r`（须先有授权） |
| knowledge 提示缺 Perl | 预检不写入；报告依赖缺口 |
| 复制或后处理失败 | 按 [预览与执行要点](workflow.md#预览与执行要点) 核退出码与产物，勿只凭“同步完成”日志 |

重装备份 `DOC_DIR/.agents` 时只移动软链本身、不跟随实体树。
