# core/engineering/sdd

可选共享模块，无用户技能入口。技能只消费 [清单](manifest.yaml) 已公开的资源。测试留在研发目录。

| 按需读取的资源 | 入口 |
| --- | --- |
| 工作空间契约 | [定位、委派与导出](contracts/workspace.md) |
| 工单契约 | [格式与就绪](contracts/ticket.md) |
| 执行契约 | [调度权与工单写入](contracts/execution.md) |
| 验收契约 | [验收证据](contracts/acceptance.md) |
| 规格模板 | [规格生成](templates/spec.md) |
| 工单模板 | [拆票时读取](templates/ticket.md) |
| 验收模板 | [记录验收](templates/acceptance.md) |
| 运行工具 | [工作空间 Python API](tools/workspace.py) |

## 只读命令

在模块目录使用 Python 3.10+ 和 PyYAML。FEATURE 可为根目录下的名称或绝对路径，显式根限制归属。省略根时沿用工作空间定位规则。

```sh
python -B scripts/sdd.py check feature-demo --root /project/.sdd
python -B scripts/sdd.py status /project/.sdd/feature-demo --root /project/.sdd
```

[入口](scripts/sdd.py) 输出单个 JSON 对象。成功退出 0，输入或检查失败退出 1，命令行用法错误退出 2。先判断 ok，再消费 ready 编号列表。errors 列出 code 及对应定位信息。图结果另含按编号索引的 statuses、dependencies、waiting（未验收前置）和 blocked（原因与解除条件）。

## 工具集成

[命令入口](tools/cli.py) 提供调度、认领、更新和只读检查。验收检查失败时，读命令返回失败并清空 ready。

- 13 同样注册 archive，复用图和验收检查做预检，归档写入与只读处理分离。
- 11 从 [tools.tickets](tools/tickets.py) 调用 inspect_feature(feature)，传入 resolve_feature 返回的绝对 Path。恢复时重新计算，结合实际认领与版本证据核实。
- 12 用 dependencies 反查受影响票。load_ticket(feature, path) 返回校验过的头部字典，依赖已转成本地编号。写回须保留原文和未知字段，变更后重检全图。
