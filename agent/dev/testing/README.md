# dev/testing · 测试运行与聚合（目标态）

> **定位**：本仓测试运行器、套件发现、环境选择、断言/夹具、报告与确定性回归入口；`agent/dev/testing/run.sh` 为聚合入口。包自身声明测试入口；测试、评测框架和工具自身回归纳入聚合。
> **边界**：不承载正式产品实现；与 `evaluation/`（行为评测）及 `integration/`（跨包/安装场景）职责分离。

## 文件级目标目录树

```text
agent/dev/testing/
├── README.md          # 职责、入口、执行矩阵与验收
├── run.sh             # 聚合入口：默认 Affected；--quick/--full/--suite/--jobs/--fail-fast/--results-dir
├── affected.py        # 按 Git 变更与反向依赖选择 Affected 套件
├── migration_harness.py  # 在隔离检出中逐套运行、核对工作树并补跑缺项
├── runner.py          # 按包声明与仓库策略生成执行计划
├── env.sh             # Bash5/Python3.10+ 选择器（只读探测）
├── static-check.sh    # Bash/Python/YAML 静态门禁
├── lib/               # assertions.sh、runner.sh
├── <suite>/           # 领域套件目录与 run.sh（含 cases/ 夹具）
└── results/           # 运行结果（默认不纳入版本控制；用 --results-dir 指到隔离目录）
```

## 执行与报告

聚合入口 `run.sh --suite NAME` 接受旧短名、仓库相对路径、唯一局部名及 `kind:name:id`。使用安装了 PyYAML 的测试 Python。按完整身份调度，短名冲突时使用完整身份。仅推断出的套件可单独点选。包内 `tests/suites.yaml` 的 `tags: [quick]` 同时加入 Quick 和 Full，无标签新项进入 Full，`explicit` 优先且须点选。

每批指定独立、尚不存在的 `--results-dir`。先检查 `report.json` 的 `complete` 与 `exit-code`，再按 `results[].identity` 复核。中断或停发缺项时 complete 为 false，已汇总的缺项标 NOT_RUN。日志路径相对批次目录，常见凭据字段与敏感环境变量值会脱敏；只有 Cookie/Set-Cookie 赋值脱敏，普通 cookie 诊断保留。`report.json` 的 `details.outcome`、`failure_category` 和 `status_counts` 提供 SKIP/ERROR/NOT_RUN 与失败类别，旧 `status` 和 `results.tsv` 语义不变；汇总的 `总计: N` 优先于独立 `Ran N tests` 之和。无法识别用例总数时 `details.cases` 为 null。

- 分级：无参数默认 Affected（干净树或无法映射时回退 Full）、Quick（快速反馈）、Full（完整回归）、Release（发行门禁，`--release` 汇总 Full、架构、隔离安装与两份真实评测报告；缺证据不放行，证据目录用 `RELEASE_EVIDENCE_ROOT` 指定）。Affected 按变更包与反向依赖选择；文档变更只跑链接/禁引/知识校验；横切入口回退 Full。
- 默认按本机核数并行套件、套件内用例和 integration 模块；`--jobs 1` 串行。默认跑完再按套件名汇总；`--fail-fast` 停止派发新套件。
- 用 `run.sh --list --quick` 和 `run.sh --list --full` 预览选集；`--strict` 让无法识别的测试布局硬失败，默认仍告警。仓库自身的快速检查由 `repository/profiles.sh` 维护，场景由 `repository/scenarios.sh` 选择。
- 聚合在失败时返回非零；`--results-dir` 保存 `results.tsv`（套件/退出码/日志）、日志与 `exit-code`；缺整轮结果时保留证据，仅用 `--suite NAME` 补跑缺项并另存。
- 只读校验与写入/故障注入测试分离；确定性测试、集成测试与行为评测不互相替代；未运行标 `NOT_RUN`。
- 环境由 `env.sh` 统一选择 Bash 5+ 与 Python 3.10+（项目 `.venv` 优先）；不改全局环境。
- 验收：套件发现真实（0 用例不得视为通过）、失败/缺项不掩盖、结果可复现、框架自身回归纳入聚合。

目标调度按变更包与反向依赖选择 Affected 套件。套件超时保留日志和非通过状态。汇总保留失败、超时与未执行明细，补跑结果按原基线核对后再合并。

## 迁移验收

在独立检出中使用工程测试环境的 Python，输出目录须在检出之外且尚不存在。先运行以下命令。

```bash
python3 -B agent/dev/testing/migration_harness.py --output "$OUT/first" test-core integration
```

每套使用新 HOME、TMPDIR 和空 INSTALL_ROOT，默认 600 秒超时，可用 `--timeout` 调整。套件仍在当前检出执行。前后摘要包括跟踪文件与未忽略的新文件。运行失败、超时或工作树变化均返回非零。

中断后保持套件名、顺序、Python 版本、工作树与超时不变，用新目录和 `--previous "$OUT/first"` 补跑缺项。已有失败原样计入，变更后须开新轮。日志仅用于本地验收，不进入发行资源。合成包、越界与中断回归随 integration 执行。
