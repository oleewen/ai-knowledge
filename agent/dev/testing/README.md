# dev/testing · 测试运行与聚合（目标态）

> **定位**：本仓测试运行器、套件注册表、环境选择、断言/夹具、报告与确定性回归入口；`agent/dev/testing/run.sh` 为聚合入口。包自身声明测试入口；测试、评测框架和工具自身回归纳入聚合。
> **边界**：不承载正式产品实现；与 `evaluation/`（行为评测）及 `integration/`（跨包/安装场景）职责分离。

## 文件级目标目录树

```text
agent/dev/testing/
├── README.md          # 职责、入口、执行矩阵与验收
├── run.sh             # 聚合入口：--quick/--full/--suite NAME/--no-integration/--results-dir
├── suite-registry.sh  # 单注册表：短名|runner|quick/full
├── env.sh             # Bash5/Python3.10+ 选择器（只读探测）
├── static-check.sh    # Bash/Python/YAML 静态门禁
├── lib/               # assertions.sh、runner.sh
├── <suite>/           # 领域套件目录与 run.sh（含 cases/ 夹具）
└── results/           # 运行结果（默认不纳入版本控制；用 --results-dir 指到隔离目录）
```

## 执行与报告

- 分级：Quick（快速反馈）、Full（完整回归）、Release（发行门禁）；Affected 按变更与依赖图动态选择。
- 包声明测试入口；仓库在 `suite-registry.sh` 注册组合与集成矩阵。
- 聚合在失败时返回非零；`--results-dir` 保存 `results.tsv`（套件/退出码/日志）、日志与 `exit-code`；缺整轮结果时保留证据，仅用 `--suite NAME` 补跑缺项并另存。
- 只读校验与写入/故障注入测试分离；确定性测试、集成测试与行为评测不互相替代；未运行标 `NOT_RUN`。
- 环境由 `env.sh` 统一选择 Bash 5+ 与 Python 3.10+（项目 `.venv` 优先）；不改全局环境。
- 验收：套件发现真实（0 用例不得视为通过）、失败/缺项不掩盖、结果可复现、框架自身回归纳入聚合。

目标调度按变更包与反向依赖选择 Affected 套件。套件超时保留日志和非通过状态。汇总保留失败、超时与未执行明细，补跑结果按原基线核对后再合并。
