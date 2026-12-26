# ToSpec 本地工具

以下路径从协调技能根目录解析。运行命令时显式指定项目的工作区根，避免在安装目录创建项目数据。

| 按需读取的资源 | 入口 |
| --- | --- |
| 工作空间契约 | [定位、委派与导出](../contracts/workspace.md) |
| 工单契约 | [格式与就绪](../contracts/ticket.md) |
| 执行契约 | [调度权与工单写入](../contracts/execution.md) |
| 验收契约 | [验收证据](../contracts/acceptance.md) |
| 规格模板 | [规格生成](../templates/spec.md) |
| 工单模板 | [拆票时读取](../templates/ticket.md) |
| 验收模板 | [记录验收](../templates/acceptance.md) |
| 运行工具 | [工作空间 Python API](../tools/workspace.py) |

## 只读命令

本地命令使用 Python 3.10+、PyYAML 和同一安装树的 core/foundation/common/markdown 模块。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py status feature-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/feature-demo --root /project/.sdd
```

[入口](../scripts/sdd.py) 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

## 工具集成

[命令入口](../tools/cli.py) 提供调度、认领、更新和只读检查。工作流统一调用 status，check 仅作兼容入口，结果相同。一次读取中图检查和状态推导共用工单快照。发布在进程内复用同一解析与校验逻辑，跨审批、写入或外改须重新读取并复核。读取或依赖图错误时 ok 为 false，禁止调度。全票 resolved 但验收不足时 ok 为 true，state 为 verifying，详见 acceptance_errors。验收通过后才为 completed。

- archive 复用工单图和验收检查做预检。归档写入与只读处理分离。
- 从 [tools.tickets](../tools/tickets.py) 调用 inspect_feature(feature)，传入 resolve_feature 返回的绝对 Path。恢复时重新计算，结合实际认领与版本证据核实。
- 用 dependencies 反查受影响票。load_ticket(feature, path) 返回校验过的头部字典，依赖已转成本地编号。写回须保留原文和未知字段，变更后重检全图。

## 安装组合

sdd 只随包提供协调能力和本地工具。外部原生技能按[调用约束](invocation.md)逐阶段核验。

- 组合点名时提供对应原生技能，校验该阶段所需能力。
- 直接或单票需要 implement。按[风险表](tospec/implement.md)补齐 tdd 和 code-review。
- 多票基础入口为 implement-spec 和 implement，逐批按同一风险表补齐能力。需要从需求开始时再加 grilling、to-spec、to-tickets。
- 只运行外部框架时不要求 ToSpec 原生技能齐备。

以当前技能所在的绝对路径为工具根。若从项目根运行，请将示例中的 scripts/ 前缀替换为该绝对路径下的 scripts/。命令不得在未指定项目根时误写入技能目录。旧工单格式不兼容时保留原件，按[工单契约](../contracts/ticket.md)报告差异，禁止静默迁移。
