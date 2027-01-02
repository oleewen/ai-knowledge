# SDD 本地工具

命令统一使用 [scripts/sdd.py](../scripts/sdd.py)，参数用 `python -B scripts/sdd.py 子命令 --help` 查看。工具路径相对技能根。若从项目根运行，将 scripts/ 换成技能目录的绝对路径加 scripts/。显式指定项目工作区根，禁止把项目数据写入安装目录。

| 子命令 | 按需阅读 |
| --- | --- |
| status、check | [定位与委派](contracts/workspace.md) · [状态与恢复线索](contracts/state.md) |
| publish | [工单、依赖与发布](contracts/ticket.md) · [变更传播](contracts/change.md) |
| schedule、dispatch | [批次建议](#批次建议) · [调度约束](contracts/execution.md) |
| acquire、claim、update、release、single-claim、single-update | [执行与写权](contracts/execution.md) |
| session、session-recover、baseline、recover、abandon | [接续和恢复](contracts/execution.md) |
| evidence-append、evidence-read、evidence-cleanup | [证据有效性](contracts/evidence.md) · [临时证据](contracts/evidence.md#任务临时证据) · [交付补录](contracts/evidence.md#交付补录) · [清理](contracts/evidence.md#临时证据清理) |
| archive | [验收](contracts/acceptance.md) · [收尾](contracts/finish.md) |
| timing | [计时与摘要](contracts/finish.md#交付计时) |

接续先用 session 只读识别。session-recover 默认为预检，显式换权会改变占用与认领。

## 只读命令

本地命令使用 Python 3.10+、PyYAML 和同一安装树的 core/foundation/common/markdown 模块。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py status spec-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/spec-demo --root /project/.sdd
```

status 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

## 工具集成

[命令入口](../scripts/sdd.py)支持调度、认领、更新和只读检查。统一用 status，check 仅作兼容入口，结果相同。图检查和状态推导共用一次读取的快照。发布在进程内复用解析与校验，跨审批、写入或外改须重新读取并复核。

| 结果 | 处理 |
| --- | --- |
| ok 为 false | 读取或依赖图错误，禁止调度。 |
| ok 为 true，state 为 verifying | 全票 resolved 但验收不足，查 acceptance_errors。 |
| state 为 completed | 验收通过，仍须单独检查 delivery。 |
| state 为 archived | 不再认领或恢复实施。核对 acceptance、delivery 和 acceptance_errors，证据不足时结果为 unknown。 |

- archive 复用工单图和验收检查做预检。归档写入与只读处理分离。
- 恢复时重新运行 status，结合原件、认领与版本证据核实。用 dependencies 反查受影响票。写回保留原文和未知字段，变更后重检全图。

## 预览与发布

发布须先预览再传入批准摘要。新 Feature 尚不存在时可直接预览，获批后创建同一路径的空目录再发布。

`criteria` 至少填一项，每项为非空单行文本。多项分别放入数组，每项生成一个复选框。纯空白、CR、LF 和 Unicode 换行符都会使整批预览或批准发布在写入前失败，不自动拆分。手工编辑时每个非空行须写成 `- [ ] 条件`，完成后可勾选为 `[x]` 或 `[X]`，禁止续行。

从协调技能目录调用，FEATURE 为指定活动目录的绝对路径。有设计时按[批次示例](capabilities/tickets.md)传 JSON 对象。无设计时如有 spec.md，批准摘要绑定其文件字节哈希。无规格文件沿用原摘要。无设计时标准输入传 JSON 数组，每项按[共享模板](../assets/ticket-template.md)只提供以下八个字段。其他字段会使整批失败，格式版本由模板提供。

```json
[{"id":"01","slug":"cancel","title":"取消订单","type":"task","blocked_by":[],"outcome":"客户可取消待付款订单","criteria":["B1 DELETE /orders/7 返回 204"],"verification":"查询订单状态为已取消"}]
```

```bash
python -B scripts/sdd.py publish "$FEATURE"
```

- **编号**。脚本只新增票。初次从 01 起分配未用数字字符串，补票从最大编号后追加。保留旧 ID，调整旧票前置另走需求变更流程。
- **预览**。统一入口返回 JSON，files 为文件全文，publishable 表示结构与确认范围检查结果。approval 绑定目标绝对路径、新文件名及全文、现有工单需求和依赖。新目标预览不建目录。向用户展示预览并保留该次摘要。
- **批准**。按[发布授权](capabilities/tickets.md)核实后将同一 JSON 输入传给 `python -B scripts/sdd.py publish "$FEATURE" --approved "$DIGEST"`。摘要只比对内容，不能代替授权。需求、依赖、重开标识或目标改变须重新预览并确认，不得自行重算摘要继续发布。仅状态、勾选或证据变化时只复检。
- **写入**。脚本在临时副本合图检查，锁内逐票排他新建，写后在进程内重读并输出 status。外改停写。中断时核对已写、待核实和未写清单，再用 status 复查现场。

比对实际文件、dependencies、ready、waiting 和批准表，回读正文核对覆盖与接口，报告路径、图和未覆盖范围。检查通过仅证明结构有效。

## 批次建议

从技能根按[动态排程](capabilities/orchestration.md)运行。两个命令只读，标准输入均为 JSON。现场模式每次重读工单图，输入只传 active、candidates 和可选的 serial_safe。N 为扣除在途执行者后的剩余名额，零名额返回空批。独立准备两次最新输入。

现场图有 claimed 或 implemented 票时，active 必须按票号列全在途资源，如 `{"01":["db"],"02":["src"]}`。使用 --preflight 时每个值改为单票的原声明对象。缺票、空声明或匿名数组均拒派。无在途票或离线回放仍可用下表数组。

- 预览用 `python -B scripts/sdd.py schedule FEATURE --limit N`。
- 派工复核用 `python -B scripts/sdd.py dispatch FEATURE --limit N`。同仓试点两次都加 --preflight。
- 静态推演用 `python -B scripts/sdd.py schedule --limit N`，输入 tickets 数组（每项含 id 和 blocked_by）的对象，可附 suggestions。N 为每轮正容量。rounds 不授予派工权。
- 离线回放省略 FEATURE，资源输入另传 ready 和完整 dependencies 映射，复用现场排序。仅兼容旧资源输入时可省略 dependencies，沿用 ready 顺序。用 `python -B scripts/sdd.py dispatch` 运行下例，不传上限时检查全部候选。available、未知或重复字段均报错。

```json
{"ready":["01","02"],"active":[],"candidates":{"01":["/work/a","db"],"02":["/work/b","db"]},"serial_safe":false}
```

| 字段 | 要求 |
| --- | --- |
| ready | 无重复票号数组 |
| active | 所有在用资源键数组 |
| candidates | 逐票列出工作区、文件和共享测试资源的非空键数组。隔离失败或必须串行时显式填 null。 |
| serial_safe | 仅确认独占且能保护原修改时设为 true。 |

编号和资源键须为无首尾空白的非空字符串。同键互斥。出现 null 时停止新增并行写入，等在途写入结束。退出 1 时整批停派并报告错误，退出 0 的 batch 仅为建议，空批等待。每票分配前复核资源并独占登记。

### 同仓试点（默认关闭）

按[验收契约](contracts/acceptance.md)获准启用后，在登记的独立集成工作树集成和验收。未启用时沿用上述无参数命令及外置工单、跨仓规则。

派工前、认领前运行 `python -B scripts/sdd.py dispatch FEATURE --limit N --preflight`。下例为省略 FEATURE 的离线回放，现场使用时去掉 ready。标准输入中 active 列全在途票的原声明，candidates 按票声明资源。替换示例中的工作树绝对路径和完整提交号。writes 相对各树根，可另报 shared（绝对路径数组）、databases（稳定标识数组）、ports（整数数组）。

~~~json
{"ready":["01"],"active":[{"workspace":"/work/b","writes":["docs"]}],"candidates":{"01":{"workspace":"/work/a","writes":["schema"]}}}
~~~

冲突票串行，范围未知不得并行，预检失败停派。只认领复核通过的 batch 内票。认领时协调者在实施者写权之外逐票独立保管 APPROVAL.json，记录已验起点和原声明。不得从回传内容生成或替换批准文件。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]}}
~~~

转 implemented 前，由协调者指定该票原文件运行 `python -B scripts/sdd.py dispatch --accept APPROVAL.json`。标准输入重复原字段并附实施提交。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]},"candidate":"<CANDIDATE>"}
~~~

接收校验失败立即停止接收，暂停相关集成，保留差异和原认领，不得降级到默认模式、扩大授权或回主工作树验收。

## 安装组合

按[调用约束](invocation.md)核验当前阶段的外部入口。旧任务沿用原工具，保留旧格式工单原件。

## Python 接口迁移

将技能目录加入导入路径，从 [scripts.api](../scripts/api.py) 导入[定位和材料快照](contracts/workspace.md)、[状态](contracts/state.md)及[验收查询](contracts/acceptance.md)。查询不认领、不更新工作区。

```python
from scripts.api import status

result = status("/project", explicit="spec-demo")
```

## 计时

用 `python -B scripts/sdd.py timing summary "$FEATURE"` 读取摘要。记录和报告沿用同一数据库与运行标识。记录成功无输出，查询成功返回 JSON，元数据或存储错误退出 1，用法错误退出 2。计时失败不替代必检结果。

## 契约 2.0.0

旧任务沿用原版本，不跨版本续办。新任务用 [sdd.py](../scripts/sdd.py) 的 publish、dispatch、timing 子命令，工作区与验收查询统一从 [scripts.api](../scripts/api.py) 导入。发布预览从 JSON 的 approval 读取摘要。调度结果增加 ok，未知参数按用法错误退出 2。
