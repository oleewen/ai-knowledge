# dev/evaluation · 行为评测运行（目标态）

> **定位**：仓库级行为评测执行、环境、证据、判分、分析、校准、基线、比较与报告；独立于 Skill 的确定性编排回归。
> **边界**：评测公共模型与断言语义归 Development Evaluation；本目录只负责本仓执行与汇总。模型超时/缺认证/夹具不足记 `not_run`，不得改写为通过。

## 文件级目标目录树

```text
agent/dev/evaluation/
├── README.md          # 职责、入口与验收
├── run.sh             # 仓库级行为评测入口
├── discovery/         # 发现被测 Skill 与用例
├── runner/            # 执行与隔离环境
├── environments/      # 模型/运行条件配置
├── evidence/          # 证据采集与脱敏（与版本化样本分离）
├── grading/           # 调用判分规则（公共模型来自 Development Evaluation）
├── analysis/          # 失败归因
├── calibration/       # 判分校准与样本
├── baselines/         # 已确认基线（随版本审阅；绑定技能/用例版本、模型与条件）
├── comparison/        # 与基线比较（新增/已解决/持续/不可比项）
├── reporting/         # 独立报告与门禁汇总
├── profiles/          # 评测 Profile
├── scenarios/         # 跨技能路由、交接、知识生产、SDX 与分发授权行为场景
└── tests/             # 评测器自身确定性回归
```

## 执行规则与验收

- 行为评测独立运行；按技能与用例版本、模型、运行条件比较已确认基线；证据模型四态 `pass/fail/not-run/inconclusive`，关键断言未通过或未运行阻断发行组合。
- 运行产物与敏感证据不进入版本化样本；共享样本归本目录，包内仅保留最小独立样本。
- 确定性测试通过不得替代未执行的行为评测；历史结果保留，不静默改写。
- 验收：真实隔离执行、证据可追溯（不含临时绝对路径/会话材料）、校准/退化比较可复现、失败分析可定位、框架自身回归通过。

## 执行与证据

评测维护者负责本入口。运行 `bash agent/dev/evaluation/run.sh` 只检查确定性路由，检查通过返回 0。显式加 `--behavior` 执行模型路由，加 `--scenarios` 运行仓库场景。旧行为脚本转发到后者，沿用原场景文件、筛选参数与历史样本。两种模式分别加 `--release` 核验完整覆盖，发行需两份真实报告均满足 `release_allowed=true`。缺少 Codex 或受控环境的 CODEX_API_KEY、超时、模拟运行均不能放行，退出 1。参数错误退出 2。

`--executor /path/to/program` 仅用于受控模拟。程序接收 routing、executor 或 scorer 作为首参数，从标准输入读提示，在私有目录运行。路由按行输出编号与选择，执行阶段写 behavior.json，评分阶段输出含 status 和 failed 的 JSON。模拟成绩看 simulation_status，真实行为保持 NOT_RUN。

`--results-dir` 指向尚不存在的批次目录，省略时使用系统临时目录下的 evaluation-<run_id>。按 report.json 内的 artifact 相对路径复核证据。仅共享报告，原始日志留在私有目录。`--out` 可另存报告，拒绝覆盖。
