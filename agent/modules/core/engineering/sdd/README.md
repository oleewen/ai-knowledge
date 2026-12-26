# core/engineering/sdd

可选共享模块，无用户技能入口。技能只消费 [清单](manifest.yaml) 已公开的资源。测试留在研发目录。

| 按需读取的资源 | 入口或交付工单 |
| --- | --- |
| 工作空间契约 | [定位、委派与导出](contracts/workspace.md) |
| 工单契约 | [格式与就绪](contracts/ticket.md) |
| 执行契约 | 10 汇总 |
| 验收契约 | 08 补齐 |
| 规格模板 | 规格生成时读取，待交付 |
| 工单模板 | [拆票时读取](templates/ticket.md) |
| 验收模板 | 记录验收时读取，待交付 |
| 运行工具 | [工作空间 Python API](tools/workspace.py) |

## 只读命令

在模块目录使用 Python 3.10+ 和 PyYAML。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py check feature-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/feature-demo --root /project/.sdd
```

[入口](scripts/sdd.py) 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

## 串行扩展交接

- 04 在 [tools/cli.py](tools/cli.py) 的 commands 注册 claim 和 update，用 set_defaults(handler=...) 绑定接收 argparse Namespace、返回含 ok 的 JSON 字典的函数。写前重新定位、检查就绪、所有权与快照。
- 08 在 read 中接续验收证据检查，失败同步置 ok 为假并清空 ready，独立推导 Feature 状态。
- 13 同样注册 archive，复用图和验收检查做预检，归档写入与只读处理分离。
- 11 从 [tools.tickets](tools/tickets.py) 调用 inspect_feature(feature)，传入 resolve_feature 返回的绝对 Path。恢复时重新计算，结合实际认领与版本证据核实。
- 12 用 dependencies 反查受影响票。load_ticket(feature, path) 返回校验过的头部字典，依赖已转成本地编号。写回须保留原文和未知字段，变更后重检全图。
- 05 保留规格模板独立导出位置，合并清单时追加 specs 资源，保留已有 include 和 exports。
