# 并行排程与派工

主 Agent 保留派工和[认领权](execution.md#编排)。按[工作树与试合并](git.md#工作树与试合并)核实隔离条件。预览和派工复核均不占用资源，不授予写权。

先按[工单状态](state.md#只读命令)筛出前置已验收的 pending 票。无耗时数据时按含本票的剩余最长依赖链分组，长链优先，组内按票号数值升序。依序尝试分配，资源冲突跳过，继续找可隔离的票。派工前与认领前重新核对工作树、写入、共享服务和容量。

## 批次建议

从技能根按[动态排程](../capabilities/orchestration.md)运行。两个命令只读，标准输入均为 JSON。现场模式每次重读工单图，输入只传 active、candidates 和可选的 serial_safe。N 为扣除在途执行者后的剩余名额，零名额返回空批。独立准备两次最新输入。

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
