# 安装参数

在源码技能目录运行 `python3 -IB scripts/install.py preview --home "$ISOLATED_HOME"`。变量指向已创建的隔离主目录，安装树为其下的 `.agents`。省略 `--home` 会使用当前主目录，默认只允许隔离写入。

用户主动安装当前仓库源码时，先运行 `python3 -IB scripts/install.py preview --activate-home --packages sdd`（以 sdd 为例），按[门禁](gates.md)批准后运行 `python3 -IB scripts/install.py apply --activate-home --packages sdd --approve "$DIGEST"`。普通预览摘要不可复用。外部技能、正式源与安装副本不接受该参数。

| 来源 | 选择方式 | 核对项 |
| --- | --- | --- |
| 当前源码 | 默认使用所在元库，可传 `--meta REPO` | `--packages kn-ontology,core/writing` 按逗号分隔，模块名相对 modules，技能用命令名 |
| 正式源 | 配置 `AGENT_OFFICIAL_GIT`，用 `--version 2026.1228.1` 或 `--lock PATH` | 版本为示例。附加根选择必须与组合一致，锁失配停止 |
| 外部技能 | 单独传一次 `--from PATH` | 执行须同时传 `--reviewed` 和 `--approve DIGEST`，禁止混用元库、正式源或包列表 |

外部技能先运行 `bash scripts/agent-install.sh preview --home "$ISOLATED_HOME" --from "$SOURCE"`。逐项只读审核来源和依赖，不运行来源代码。向用户展示风险与计划，获明确批准后，将该次预览的 `approval` 值作为 `DIGEST`，运行以下命令。

```bash
bash scripts/agent-install.sh apply --home "$ISOLATED_HOME" --from "$SOURCE" --reviewed --approve "$DIGEST"
```

`--reviewed` 仅确认已完成独立审核，限外部技能执行时使用。来源、内容、依赖、目标或动作变化后，须重新预览、审核并取得批准。

源码不指定包时，选择 33 个默认技能与 `core/engineering/contracts`、`core/writing`、`core/foundation/scripts/lib`。两个发布技能须显式选择。单模块示例为 `--packages core/writing`。既有同源环境保留未选根。

执行时保留来源、目标与选择，将 `preview` 换为 `apply` 并附 `--approve DIGEST`。降级另须明确授权和 `--allow-downgrade`。工作区、IDE 选择属于引导参数。
