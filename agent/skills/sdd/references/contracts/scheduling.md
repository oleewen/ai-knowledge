# 并行排程与派工

主 Agent 保留派工和[认领权](execution.md#编排)。按[工作树与试合并](git.md#工作树与试合并)核实隔离条件。预览和派工复核均不占用资源，不授予写权。

先按[工单状态](state.md#只读命令)筛出前置已验收的 pending 票。无耗时数据时按含本票的剩余最长依赖链分组，长链优先，组内按票号数值升序。依序尝试分配，资源冲突跳过，继续找可隔离的票。派工前与认领前重新核对工作树、写入、共享服务和容量。

## 批次建议

从技能根按[动态排程](../capabilities/orchestration.md)运行。两个命令只读，标准输入均为 JSON。现场模式每次重读工单图，基础输入为 active、candidates，可选 serial_safe、priority_groups。新流程另传 resource_version。N 为扣除在途执行者后的剩余名额，零名额返回空批。独立准备两次最新输入。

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

### 动态补位与物理资源

新任务在 schedule、dispatch 两次现场命令都加 --preflight，输入指定 `resource_version: 2`。未指定版本的键数组、writes 试点和旧接收记录按原契约回放，冻结任务使用匹配版本。上述 null 整批停派规则仅用于旧版。新流程示例见下。

~~~json
{"resource_version":2,"priority_groups":[["03"],["01","02"]],"active":{"04":{"workspace":"/work/slow","ports":[8080]}},"candidates":{"01":{"workspace":"/work/a","planned":true},"02":null,"03":{"workspace":"/work/b","planned":true,"ports":[8080]}}}
~~~

假设三票均就绪且两个预留目录尚不存在，一个名额先试 03，端口冲突后派 01。02 资源未知只暂缓该票。deferred 列出本轮实际检查到的缺失、无效或无法核实资源的候选票。04 退出并经核实释放端口后立即重算。active 须列全在途及其他实际占用，未知、缺票或无法查清时暂停新增并行写入。

1. 主 Agent 从宿主和工作树上限扣除在途执行、审查、集成、验证开销，结合 CPU、内存和测试进程给出剩余名额，未知时降并发。释放工作树后仍要核算审查席位。独立审查不能降级。
2. 核实真实前置、当前步骤所需外部能力、授权和阻断。未满足的候选暂填 null。priority_groups 按优先级从高到低列不重复票号，依次考虑恢复集成分支和全局阻断、下游修复与关键链、高风险审查、普通实施、常规审查和优化。按等待时间提升长期未获派工作。组内和未分组票沿用关键路径及票号顺序。分组不能提升未就绪票。静态排程及离线回放不得用于认领。
3. 每票声明 workspace。待 start 新建时加 `planned: true`，使用父目录已存在的规范绝对路径。已有工作树核实 Git 根。shared、databases、ports 格式同下。硬链接、树外缓存等实际共用资源须显式列入 shared。可选 writes 仅辅助发现物理别名，跨树同名文件不互斥。独占作业标 `exclusive: true`，另排无在途占用且 serial_safe 为 true 的窗口。
4. 每次分配前重新读取现场图、发布完整性、占用、候选版本和基线。变化即重算。仅取 dispatch 输出 resources 中全部在途认领与本次单票的键数组交给 start，核对 workspace、分支、票版本、认领签名和启动复核结果。键数组只表达精确互斥，必须先运行物理预检核对父子目录和独占窗口。保持认领锁内的批次复核，未核验批次不得启动。只由主 Agent 串行登记和派工。
5. 有通知时收到完成事件或输出立即按执行实例、票号、尝试和提交重查宿主终态与现场。忽略重复及过期消息。进度、成功提示不能覆盖失败退出。缺通知用宿主等待接口查询，超时标待核实，提前退出、失败或中断保留认领和差异，按[恢复条件](execution.md)处理。确认完成、失败或资源释放即重算独立票，不等整批或固定周期，不凭通知写票、换人或释放占用。

### 协作和接收

优先派独立就绪票。剩余容量可由主 Agent 直接分配关键长票的独立部分，责任人唯一。协作者只在同树独立文件上做 TDD 和局部检查，不转委派、不写票、不提交。发现重叠即停该文件，交回片段或补丁。主 Agent 复查 mtime_ns、SHA-256 和用户差异后统一应用共享改动，收齐全部交回才做整票自检和分批提交。

主 Agent 在实施者写权外保留原 base 和 declaration。接收前对照业务快照、[设计修订](change.md)、原认领和现场，检查完整差异、未跟踪内容和用户修改。业务内新增文件无需预报或审批。兼容有据可继续，越界拒收，归属或影响未知暂停相关链。核实后从原记录独立派生 REVIEW.json，保留原件。仅协调者可填写范围和兼容结论，工具不推断业务语义。

~~~json
{"resource_version":2,"base":"<BASE>","declaration":{"workspace":"/work/a","planned":true},"review":{"candidate":"<CANDIDATE>","in_scope":true,"compatible":true}}
~~~

运行 `python -B scripts/sdd.py dispatch --accept REVIEW.json`，标准输入仅含原 base、declaration 和完整 candidate。复核通过仍须单独验收。跨树同名文件保留两票提交和冲突解决差异，逐票试合并，复验双方行为、幂等、接口和数据约束。行冲突未解或自动合并后语义冲突未解均不得登记集成。

### 同仓试点（默认关闭）

按[验收契约](acceptance.md#同仓试点（默认关闭）)获准启用后，在登记的独立集成工作树集成和验收。未启用时沿用不带 --preflight 的命令及外置工单、跨仓规则。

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
