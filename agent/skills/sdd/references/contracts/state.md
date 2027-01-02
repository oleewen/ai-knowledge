# 状态查询与恢复

从技能根导入 [scripts.api](../../scripts/api.py)。例如 `status("/project", explicit="spec-demo")` 返回完整结果。省略 explicit 时按[工作区定位规则](workspace.md#定位与委派)核对 context 和 associated。多个候选会列在 WorkspaceError 中。只在 explicit 明确指向指定根的 archive 子目录下的 Spec 且无其他线索时查询归档。

## 状态来源

- 保留原有工单图、ok、state 与 acceptance_errors 的[含义](acceptance.md#只读接口)。statuses 来自原票。resolved 后仍须按当前验收上下文复核实测证据。仓库版本由验收接口从 Git 读取。
- 活动 Spec 即使 acceptance 为 completed，delivery 仍为 pending。显式查询时 archived 仅表示归档位置。按当前上下文复核归档证据通过后两者才为 completed，否则均为 unknown，查 acceptance_errors 后人工核实，不重新执行归档。归档前无法从本查询证明交付已经结束。
- stage 和 step 表示当前阶段与步骤，next 提示下一步。discrepancies 列出原票与恢复线索的差异，有差异先 reconcile。session 仅返回[会话识别](execution.md#只读会话识别)的建议；其中 continue 表示有效凭据可跨会话续接，manual 表示应展示提供凭据或强制换权选项。写入前仍须核查占用、凭据、认领及版本。查询不写入或授予权限。
- 按需传 view 为 progress、tickets 或 acceptance，分别查看进度、票图或验收与交付。各视图均保留图检查结果、state 和差异。

## 可选恢复线索

活动 Spec 下的 state.yaml 只记编排位置和恢复时要核对的预期。字段均为可选非空字符串。例子记录准备复核的工单。

```yaml
stage: development
step: implement
issue: "01"
expected_status: claimed
```

无票时可记录 goal、framework、requirements 或 development 阶段和中断步骤。此时 next 为 resume 表示先复核中断现场。存在工单时以原票与验收结果推导 development 或 delivery。未知字段不参与推导。重复键、无法解析的内容和符号链接会阻止读取。不要在这里保存凭据、版本、验收结论或交付证明。

## 只读命令

运行条件见[本地工具](../commands.md)。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py status spec-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/spec-demo --root /project/.sdd
```

[入口](../../scripts/sdd.py) 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

### 工具集成

[命令入口](../../scripts/sdd.py)支持调度、认领、更新和只读检查。统一用 status，check 仅作兼容入口，结果相同。图检查和状态推导共用一次读取的快照。发布在进程内复用解析与校验，跨审批、写入或外改须重新读取并复核。

| 结果 | 处理 |
| --- | --- |
| ok 为 false | 读取或依赖图错误，禁止调度。 |
| ok 为 true，state 为 verifying | 全票 resolved 但验收不足，查 acceptance_errors。 |
| state 为 completed | 验收通过，交付状态另查 delivery。 |
| state 为 archived | 核实归档证据，不再认领或恢复实施。 |

- archive 复用工单图和验收检查做预检。归档写入与只读处理分离。
- 恢复时重新运行 status，结合原件、认领与版本证据核实。用 dependencies 反查受影响票。写回保留原文和未知字段，变更后重检全图。
