# 仓库研发入口

从仓库根运行。正式功能使用领域包导出，研发设施不随包安装。

## 执行矩阵

| 能力 | 入口 | 用途 |
| --- | --- | --- |
| [测试](testing/README.md) | `bash agent/dev/testing/run.sh --quick` | 聚合确定性回归、隔离安装和跨包集成检查 |
| [路由契约](evaluation/README.md) | `bash agent/dev/evaluation/run.sh` | 独立检查全部 Skill 路由样本 |
| [架构](architecture/README.md) | `bash agent/dev/architecture/run.sh` | 检查依赖与公开边界 |
| [迁移](migrations/README.md) | [登记表](migrations/registry.yaml) | 查阅预览、执行和恢复条件 |
| [维护](tooling/README.md) | [严格导航](tooling/tools/validate-guide.sh) | 核对入口、链接与引用 |

## 执行规则

- 发行放行依赖 Full、架构和隔离安装检查。
- 高风险 Skill 变更使用真实任务进行人工行为验收，验收记录跟随现有变更记录。
- 运行数据写入可配置的研发运行目录，敏感证据独立管理。
- 一次性仓库迁移默认停用，产品可复用迁移能力归所属领域模块。
- 正式领域实现只保留薄入口适配，`dev/` 不得被模块或 Skill 正式运行引用。
