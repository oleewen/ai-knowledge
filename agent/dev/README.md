# Dev 研发基础设施（目标态）

> **定位**：本仓研发设施，维护测试、评测、集成、迁移与工具五类目录；Development 维护可复用规范与模型，`dev/` 负责本仓执行。研发设施不进入正式运行包、不作为运行依赖。
> **边界**：正式领域实现归还领域包（知识校验、联邦写入、实体转换等），`dev/` 不承载正式产品实现。

## 五类目录与执行矩阵

| 目录 | 职责 | 独立入口 |
| --- | --- | --- |
| `testing/` | runner / registry / profiles / assertions / fixtures / environments / reporting / tests / run.sh；包声明测试入口、仓库注册组合与集成矩阵；Quick/Full/Release 分级、Affected 按变更与依赖图选择 | `agent/dev/testing/run.sh`、`static-check.sh`、`env.sh` |
| `evaluation/` | discovery / runner / environments / evidence / grading / analysis / calibration / baselines / comparison / reporting / profiles / tests / run.sh；行为评测独立于 Skill 确定性回归 | `agent/dev/evaluation/run.sh` |
| `integration/` | architecture / modules / skills / knowledge / sdx / validation / distribution / compatibility / platforms / scenarios / fixtures / matrix.py；覆盖源码树与隔离安装树、跨包组合与平台 | `python3 -m unittest discover -s agent/dev/integration` 或 testing runner |
| `migrations/` | `registry.yaml` 登记计划中/可执行/已完成/历史归档/已停用；每项提供说明/预览/执行/核验/恢复/历史样本/专项回归；历史迁移默认停用 | 各迁移入口 + registry |
| `tooling/` | architecture / manifests / references / inventory / generation / release / maintenance / tests；审计导入、声明、循环、边界、公开资源、职责与研发依赖，报告未覆盖范围 | `architecture.py` 等只读工具 |

## 文件级目标目录树

```text
agent/dev/
├── README.md            # 五类目录职责、研发入口与执行矩阵
├── testing/             # 聚合器、注册表、环境选择、断言、夹具、报告、run.sh
│   ├── run.sh           # 聚合入口（--quick/--full/--suite/--results-dir）
│   ├── suite-registry.sh# 单注册表（短名|runner|模式）
│   ├── env.sh           # 环境选择器（Bash5/Python3.10+）
│   ├── static-check.sh  # 静态门禁（Bash/Python/YAML）
│   ├── lib/             # 断言与 runner 库
│   └── <suite>/         # 领域套件与 run.sh
├── evaluation/          # 行为评测（discovery/runner/environments/evidence/grading/analysis/calibration/baselines/comparison/reporting/profiles/tests/scenarios）
├── integration/         # 跨包/安装场景验证（architecture/modules/skills/knowledge/sdx/validation/distribution/compatibility/platforms/scenarios/fixtures/matrix.py）
├── migrations/          # registry.yaml + 一次性迁移（默认停用；历史样本隔离）
└── tooling/             # architecture/manifests/references/inventory/generation/release/maintenance/tests
```

## 执行规则与数据隔离

- 确定性测试、隔离安装/跨包集成、真实行为评测、研发框架自身确定性回归分别报告；框架自身的回归纳入聚合。
- 行为评测独立运行；发行组合的关键门禁为行为评测与隔离验收，确定性测试通过不得替代未执行评测；未运行标 `NOT_RUN`。
- 运行数据统一写入可配置、默认不纳入版本控制的研发运行目录，按 `testing/`、`evaluation/`、`integration/`、`reports/`、`workspaces/`、`cache/`、`temporary/` 隔离；包内保留最小独立样本，经确认的固定样本/基线可随版本审阅，敏感证据独立管理。
- `migrations/` 一次性仓库级迁移默认停用，人工参考样例与有效测试隔离；产品可复用迁移能力归所属领域模块。
- 只读校验与含写入/故障注入测试分离；`agent/dev/testing/run.sh` 支持 `--results-dir` 保留套件日志/退出码。
- 正式领域实现只保留薄入口适配，迁移/兼容转换归领域包；`dev/` 不得被模块或 Skill 正式运行引用（ARCH-03）。
