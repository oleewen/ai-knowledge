# ToSpec 本地工具

工具路径相对技能根。若从项目根运行，将 scripts/ 换成技能目录的绝对路径加 scripts/。显式指定项目工作区根，禁止把项目数据写入安装目录。

| 按需读取的资源 | 入口 |
| --- | --- |
| 工作空间契约 | [定位、委派与导出](contracts/workspace.md) |
| 工单契约 | [格式与就绪](contracts/ticket.md) |
| 执行契约 | [调度权与工单写入](contracts/execution.md) |
| 已由续作验收的遗留认领 | [异常释放 abandon](contracts/execution.md#凭据遗失后的异常释放) |
| 验收契约 | [验收证据](contracts/acceptance.md) |
| 规格模板 | [规格生成](../assets/spec-template.md) |
| 工单模板 | [拆票时读取](../assets/ticket-template.md) |
| 验收模板 | [记录验收](../assets/acceptance-template.md) |
| 只读 Python API | [工作空间](contracts/workspace.md#定位与委派) · [验收与摘要](contracts/acceptance.md#只读接口) |

## 只读命令

本地命令使用 Python 3.10+、PyYAML 和同一安装树的 core/foundation/common/markdown 模块。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py status spec-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/spec-demo --root /project/.sdd
```

[入口](../scripts/sdd.py) 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

## 工具集成

[命令入口](../scripts/sdd.py)支持调度、认领、更新和只读检查。统一用 status，check 仅作兼容入口，结果相同。图检查和状态推导共用一次读取的快照。发布在进程内复用解析与校验，跨审批、写入或外改须重新读取并复核。

| 结果 | 处理 |
| --- | --- |
| ok 为 false | 读取或依赖图错误，禁止调度。 |
| ok 为 true，state 为 verifying | 全票 resolved 但验收不足，查 acceptance_errors。 |
| state 为 completed | 验收通过。 |

- archive 复用工单图和验收检查做预检。归档写入与只读处理分离。
- 恢复时重新运行 status，结合原件、认领与版本证据核实。用 dependencies 反查受影响票。写回保留原文和未知字段，变更后重检全图。

## 预览与发布

[发布脚本](../scripts/publish.py) 要求先预览再传入批准摘要。新 Feature 尚不存在时可直接预览，获批后创建同一路径的空目录再发布。

`criteria` 至少填一项，每项为非空单行文本。多项分别放入数组，每项生成一个复选框。纯空白、CR、LF 和 Unicode 换行符都会使整批预览或批准发布在写入前失败，不自动拆分。手工编辑时每个非空行须写成 `- [ ] 条件`，完成后可勾选为 `[x]` 或 `[X]`，禁止续行。

从协调技能目录调用，FEATURE 为指定活动目录的绝对路径。标准输入传 JSON 数组，每项按[共享模板](../assets/ticket-template.md)只提供以下八个字段。其他字段会使整批失败，格式版本由模板提供。

```json
[{"id":"01","slug":"cancel","title":"取消订单","type":"task","blocked_by":[],"outcome":"客户可取消待付款订单","criteria":["B1 DELETE /orders/7 返回 204"],"verification":"查询订单状态为已取消"}]
```

```bash
python -B scripts/publish.py "$FEATURE"
```

- **编号**。脚本只新增票。初次从 01 起分配未用数字字符串，补票从最大编号后追加。保留旧 ID，调整旧票前置另走需求变更流程。
- **预览**。首行 `approval: DIGEST` 绑定目标绝对路径、新文件名及全文、现有工单需求和依赖。新目标预览不建目录。向用户展示预览并保留该次摘要。
- **批准**。用户批准后将同一 JSON 输入传给 `python -B scripts/publish.py "$FEATURE" --approved "$DIGEST"`。摘要只比对内容，不能代替授权。需求、依赖、重开标识或目标改变须重新预览并确认，不得自行重算摘要继续发布。仅状态、勾选或证据变化时只复检。
- **写入**。脚本在临时副本合图检查，锁内逐票排他新建，写后在进程内重读并输出 status。外改停写。中断时核对已写、待核实和未写清单，再用 status 复查现场。

比对实际文件、dependencies、ready、waiting 和批准表，回读正文核对覆盖与接口，报告路径、图和未覆盖范围。检查通过仅证明结构有效。

## 批次建议

默认使用资源键模式。仅在存在候选时，从技能根运行[资源调度脚本](../scripts/dispatch.py) `python -B scripts/dispatch.py`。脚本只核对资源，不判断技能可用性或授予写权。标准输入为 JSON，仅接受 ready、active、candidates 和可选的 serial_safe。available、未知或重复字段均报错。例如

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

派工前、认领前运行 `python -B scripts/dispatch.py --preflight`。标准输入中 active 列全在途票的原声明，candidates 按票声明资源。替换示例中的工作树绝对路径和完整提交号。writes 相对各树根，可另报 shared（绝对路径数组）、databases（稳定标识数组）、ports（整数数组）。

~~~json
{"ready":["01"],"active":[{"workspace":"/work/b","writes":["docs"]}],"candidates":{"01":{"workspace":"/work/a","writes":["schema"]}}}
~~~

冲突票串行，范围未知不得并行，预检失败停派。只认领复核通过的 batch 内票。认领时协调者在实施者写权之外逐票独立保管 APPROVAL.json，记录已验起点和原声明。不得从回传内容生成或替换批准文件。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]}}
~~~

转 implemented 前，由协调者指定该票原文件运行 `python -B scripts/dispatch.py --accept APPROVAL.json`。标准输入重复原字段并附实施提交。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]},"candidate":"<CANDIDATE>"}
~~~

接收校验失败立即停止接收，暂停相关集成，保留差异和原认领，不得降级到默认模式、扩大授权或回主工作树验收。

## 安装组合

sdd 仅含协调能力和本地工具。按[调用约束](invocation.md)核验当前阶段的外部入口。

- 组合点名只核验对应阶段入口及其所需能力。
- 实施需要 implement。复杂模式另需 implement-spec，缺失按[接管约束](tospec/implement-spec.md)处理。按[风险表](tospec/implement.md)逐批补齐 tdd 和 code-review。
- 按实际经过的阶段核验 [@grilling](invocation.md#追问入口)、to-spec、to-tickets，跳过的阶段不要求安装。
- 只运行外部框架时不要求 ToSpec 原生技能齐备。

旧工单格式不兼容时保留原件，按[工单契约](contracts/ticket.md)报告差异，禁止静默迁移。

## Python 接口迁移

以技能目录为导入根，工作区与验收接口分别从 `scripts.lib.workspace` 和 `scripts.lib.acceptance` 导入。旧的 `tools` 包路径不再提供。清单导出名和 CLI 调用方式保持不变。
