# 仓库研发入口

从仓库根运行。正式功能使用领域包导出，研发设施不随包安装。

## 五类目录与执行矩阵

| 能力 | 入口 | 用途 |
| --- | --- | --- |
| [测试](testing/README.md) | `bash agent/dev/testing/run.sh --quick` | [自动发现](testing/runner.py)包声明并按仓库策略聚合确定性回归，跨包和隔离安装场景见[集成入口](testing/integration/run.sh) |
| [评测](evaluation/README.md) | [run.sh](evaluation/run.sh) | 独立采集和评审行为证据 |
| [架构](architecture/README.md) | `bash agent/dev/architecture/run.sh` | 只读检查依赖与公开边界 |
| [迁移](migrations/README.md) | [登记表](migrations/registry.yaml) | 按项查阅预览、执行和恢复条件，登记不触发执行 |
| [维护](tooling/README.md) | [严格导航](tooling/tools/validate-guide.sh) | 核对入口、链接与引用 |

## 执行规则与数据隔离

- 确定性测试、隔离安装/跨包集成、真实行为评测、研发框架自身确定性回归分别报告；框架自身的回归纳入聚合。
- 行为评测独立运行；发行组合的关键门禁为行为评测与隔离验收，确定性测试通过不得替代未执行评测；未运行标 `NOT_RUN`。
- 运行数据统一写入可配置、默认不纳入版本控制的研发运行目录，按 `testing/`、`evaluation/`、`integration/`、`reports/`、`workspaces/`、`cache/`、`temporary/` 隔离；包内保留最小独立样本，经确认的固定样本/基线可随版本审阅，敏感证据独立管理。
- `migrations/` 一次性仓库级迁移默认停用，人工参考样例与有效测试隔离；产品可复用迁移能力归所属领域模块。
- 只读校验与含写入/故障注入测试分离；`agent/dev/testing/run.sh` 支持 `--results-dir` 保留套件日志/退出码。
- 正式领域实现只保留薄入口适配，迁移/兼容转换归领域包；`dev/` 不得被模块或 Skill 正式运行引用（ARCH-03）。
