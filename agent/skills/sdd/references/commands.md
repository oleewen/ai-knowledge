# SDD 本地工具

命令统一使用 [scripts/sdd.py](../scripts/sdd.py)，参数用 `python -B scripts/sdd.py 子命令 --help` 查看。工具路径相对技能根。若从项目根运行，将 scripts/ 换成技能目录的绝对路径加 scripts/。显式指定项目工作区根，禁止把项目数据写入安装目录。

| 子命令 | 按需阅读 |
| --- | --- |
| status、check | [定位与委派](contracts/workspace.md) · [状态与恢复线索](contracts/state.md) |
| publish | [工单、依赖与发布](contracts/ticket.md) · [变更传播](contracts/change.md) |
| schedule、dispatch | [批次建议](contracts/scheduling.md#批次建议) |
| acquire、claim、update、release、single-claim、single-update | [执行与写权](contracts/execution.md) |
| session、baseline | [识别会话](contracts/execution.md#只读会话识别) · [建立基线](contracts/execution.md#建立基线) |
| recover | [跨会话恢复](contracts/execution-recovery.md#跨会话恢复) |
| session-recover、abandon | [换权](contracts/execution-recovery.md#原地换权与中断续做) · [异常释放](contracts/execution-recovery.md#凭据遗失后的异常释放) |
| evidence-append、evidence-read、evidence-cleanup | [证据有效性](contracts/evidence.md) · [临时证据](contracts/evidence.md#任务临时证据) · [交付补录](contracts/evidence.md#交付补录) · [清理](contracts/evidence.md#临时证据清理) |
| archive | [归档预检与执行](contracts/finish.md#归档) |
| timing | [计时与摘要](contracts/finish.md#交付计时) |

任务暂停、中断或上下文压缩后恢复，先用 session 只读识别。有效 `SDD_TOKEN` 可直接跨会话续接；凭据缺失或无效时按返回选项引导提供凭据或强制换权。session-recover 默认为只读预检，`--auto` 固定拒绝，只有 `--approve DIGEST` 会变更占用与认领。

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
- **批准**。按[发布授权](capabilities/tickets.md)核实后将同一 JSON 输入传给 `python -B scripts/sdd.py publish "$FEATURE" --approved "$DIGEST"`。v2 另须核实本次写权并追加 `--authorized`，见[整批发布和中断补发](contracts/ticket.md#v2-整批发布和中断补发)。摘要只比对内容，不能代替授权。需求、依赖、重开标识或目标改变须重新预览并确认，不得自行重算摘要继续发布。仅状态、勾选或证据变化时只复检。
- **写入**。脚本在临时副本合图检查，锁内逐票排他新建，写后在进程内重读并输出 status。外改停写。中断时核对已写、待核实和未写清单，再用 status 复查现场。

比对实际文件、dependencies、ready、waiting 和批准表，回读正文核对覆盖与接口，报告路径、图和未覆盖范围。检查通过仅证明结构有效。

## 批次建议

见[排程与派工](contracts/scheduling.md#批次建议)。

### 同仓试点（默认关闭）

见[试点预检与接收](contracts/scheduling.md#同仓试点（默认关闭）)。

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
