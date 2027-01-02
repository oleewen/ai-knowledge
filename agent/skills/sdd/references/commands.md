# SDD 本地工具

命令统一使用 [scripts/sdd.py](../scripts/sdd.py)，参数用 `python -B scripts/sdd.py 子命令 --help` 查看。工具路径相对技能根。若从项目根运行，将 scripts/ 换成技能目录的绝对路径加 scripts/。显式指定项目工作区根，禁止把项目数据写入安装目录。

| 子命令 | 按需阅读 |
| --- | --- |
| status、check | [定位与委派](contracts/workspace.md) · [状态与恢复线索](contracts/state.md) |
| publish | [工单、依赖与发布](contracts/ticket.md) · [变更传播](contracts/change.md) |
| schedule、dispatch | [批次建议](#批次建议) · [调度约束](contracts/execution.md) |
| acquire、claim、update、release、single-claim、single-update | [执行与写权](contracts/execution.md) |
| session、session-recover、baseline、recover、abandon | [接续和恢复](contracts/execution.md) |
| evidence-append、evidence-read、evidence-cleanup | [证据有效性](contracts/evidence.md) · [临时证据](#任务临时证据) |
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

## 任务临时证据

仅在当前适配页启用任务临时证据时使用。原始协调者在原始工作区根运行，SDD 指向技能目录。子 Agent 只回传结果。首次正式执行用 --new 加任务名称（1–80 个文字、数字、下划线或短横线），保存返回的完整 task，跨阶段和会话原样传入 TASK。同名新任务另建，候选不唯一先询问。

```sh
printf '%s\n' '{"stage":"impact","version":"abc","dependencies":{"base":"123"},"result":"passed","basis":["pytest 7 passed"],"body":"回归通过，未发现关键缺口。"}' |
  python -B "$SDD/scripts/sdd.py" evidence-append --workspace "$PWD" --new 交付
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
```

后续追加将 --new 交付换为 --task "$TASK"，仍从标准输入传 JSON。追加默认写入，加 --dry-run 只预览，返回 written 为 false，预览标识不保留。每次在 `.sdd/evidence/<名称-唯一ID>/` 独占新建八位序号 Markdown。并发冲突或写入失败先复读核实，保留现场，禁止覆盖。临时记录不自动提交，不改忽略规则，简单模式不创建规格或工单。

输入严格为示例六字段。stage 取 impact 或 delivery，version 是输入版本，dependencies 为依赖名到版本或摘要的字符串映射，result 为结果文本（分析用 passed、blocked 或 failed），basis 为非空依据文本数组，body 为结论和缺口正文。文本非空。除 body 外写入 YAML 头，另含 task 和从 1 开始的 sequence。读取验证归属、格式与连续次序，records 按次序返回全部记录。读取成功只表示历史可解析，当前依赖及交付条件另核。

接续时先核实任务标识。同名候选无法唯一匹配时先询问，不按时间猜测。活动定位排除 archive。显式查询归档路径只回查完成状态。无规格时结合交付产物、可用 Git 记录和对话核实，证据不足先询问，不新建长期完成标记。

```sh
printf '%s\n' '{"stage":"impact","version":"abc","dependencies":{"base":"123"}}' |
  python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK" --current
```

--current 从标准输入只接收 stage、version 和 dependencies。追加和查询的 JSON 及历史 YAML 各层均拒绝重复字段。协调者按阶段核实输入版本和完整依赖映射，影响分析纳入相关代码摘要，交付检查纳入相关合并目标及版本，排除无关材料。命令保留 records，另返回三项完全匹配且序号最大的记录 latest。无匹配时 latest 为 null，重验受影响项。最新适用结果失败或阻断时不得回退到旧成功记录。ok 仅表示读取成功。若返回 incomplete=true，说明追加时中断，latest 为空。先核实已生效操作，再按原 stage、version、dependencies 补录缺项。尚未完成写入的临时文件须按原文补录，工具核对文件身份和原定内容前缀。文件被替换或无法核实时保留现场，不得删除。若在创建临时文件后、记录文件身份前中断，补录使用新文件名。原临时文件需人工核实，仍会触发洁净检查。

## 交付补录

沿用[任务临时证据](#任务临时证据)的六字段和原 task。正式交付用 stage=delivery，在操作前记录 pending 和清单，逐项核实后追加 progress。依据写明授权范围、动作、操作前后版本或路径与核验结果。中断、失败和拒绝分别用 interrupted、failed、declined。仅整项交付成功写 result=completed。只读预检不写记录。

记录失败先暂停并报告。按[中断恢复](contracts/finish.md#中断恢复)核实实际结果。以下示例仅适用于已核实归档为最后一步且缺少成功记录的情况。用实际输入和依据替换示例值。

```sh
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
printf '%s\n' '{"stage":"delivery","version":"abc","dependencies":{"archive":".sdd/archive/spec-demo"},"result":"completed","basis":["批准清单已逐项核对，原目录已移走，目标材料一致，status 为 archived"],"body":"补录归档，全部交付操作已核实。"}' |
  python -B "$SDD/scripts/sdd.py" evidence-append --workspace "$PWD" --task "$TASK"
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
```

补录只追加缺失的事实。若复读发现已写入，直接核对该条，不重复追加。尚有待办时补录进度，不能标记完成。

## 临时证据清理

仅在当前适配页明确授权自动清理时，由原始协调者在核实全部交付操作成功并复读最终记录后自动执行。无资源的简单任务同样适用，无须另行确认。中断、拒绝、交付失败或补录未完成时保留现场。

```sh
python -B "$SDD/scripts/sdd.py" evidence-cleanup --workspace "$PWD" --task "$TASK"
```

正式追加时工具将每个任务的回执保存在 `.sdd/evidence` 目录的扩展属性中，绑定任务路径、目录及文件身份、修改时间和内容摘要。无需手动保存。文件系统须支持目录扩展属性及目录锁。属性缺失、超限或归属冲突时停止相关操作，禁止从待删文件重建回执。

清理先核对回执与最后一条 delivery / completed 记录，再从最早一条开始逐份隔离、复核并移除。仅清空后移除本任务目录。移除目录前保存最终清理回执，移除后再释放回执。若此时中断，仍用原任务标识重试，工具核实归属后只执行剩余清理。preserved 列出保留的未知项。失败时核对 remaining 和 errors，若已有交付成功依据，报告交付成功及遗留路径。排除故障后用原 TASK 重跑上方命令，只处理剩余项，不重做合并或归档。隔离项恢复冲突时保留两处内容，先人工核实。
