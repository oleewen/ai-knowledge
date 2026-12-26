# core/engineering/sdd

可选共享模块，无用户技能入口。技能只消费 [清单](manifest.yaml) 已公开的资源。测试留在研发目录。

| 按需读取的资源 | 入口或交付工单 |
| --- | --- |
| 工作空间契约 | [定位、委派与导出](contracts/workspace.md) |
| 工单契约 | 03 补齐 |
| 执行契约 | 10 汇总 |
| 验收契约 | 08 补齐 |
| 规格模板 | 规格生成时读取，待交付 |
| 工单模板 | 拆票时读取，待交付 |
| 验收模板 | 记录验收时读取，待交付 |
| 运行工具 | [工作空间 Python API](tools/workspace.py) |

03 接入公共命令时建议将 `--root`、`--feature`、`--issue` 分别映射到 root、explicit、issue。委派工单绝对路径可同时用作 context 和 issue。命令及后续资源随负责票交付后再登记导出。
