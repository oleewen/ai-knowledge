# SDD 参考索引

| 何时读 | 入口 |
| --- | --- |
| 确认授权和停止条件 | [门禁](gates.md) |
| 选择框架、模式或阶段 | [工作流](workflow.md) |
| 核实 Spec Kit、OpenSpec、ToSpec 或自定义流程 | [框架发现](frameworks.md) |
| 调用原生技能或交接子任务 | [调用约束](invocation.md) |
| 定位工作区、查工单契约或执行命令 | [本地工具](commands.md) |
| 实际结果与预期不符 | [排障](gotchas.md) |

## ToSpec 契约

| 何时读 | 入口 |
| --- | --- |
| 定位活动目录或委派工作区 | [工作区](contracts/workspace.md) |
| 发布或补录工单 | [工单](contracts/ticket.md) |
| 调度、认领或恢复 | [执行](contracts/execution.md) |
| 留证、核验或重开 | [验收](contracts/acceptance.md) |
| 核对合并、清理、归档和中断恢复 | [操作契约](contracts/finish.md) |

## ToSpec 阶段预设

按[调用约束](invocation.md)核实实际入口和授权。仅加载当前阶段及其必要活动的预设。

| 阶段 | 默认方式 | 结果与交接 |
| --- | --- | --- |
| [@grilling](tospec/grilling.md) | 按[入口优先级](invocation.md#追问入口)调用 | 对话共识和未决项 |
| [to-spec](tospec/to-spec.md) | 受限调用 | 规格预览或授权落盘 |
| [to-tickets](tospec/to-tickets.md) | 受限调用 | 工单预览或批准发布 |
| [implement-spec](tospec/implement-spec.md) | 原生主持编排，受限调用 | 仅建议，或委派实施后串行集成、联合验收后转收尾 |
| [implement](tospec/implement.md) | 受限调用 | 按实施授权本地提交，直接任务和独立单票验收后转收尾，委派交接即停 |
| [tdd](tospec/tdd.md) | 完整调用 | 指定行为验证 |
| [code-review](tospec/code-review.md) | 低风险复用方法，高风险独立双轴审查 | 只读报告 |
| [影响分析](tospec/change-impact-analysis.md) | 调用 change-impact-analysis | 独立交回风险结论，完整流程通过后转归档交付 |
| [归档交付](tospec/finish.md) | sdd 核对清单与授权 | 独立交回，完整流程按结果转复盘 |
| [允许复盘](tospec/retro.md) | 仅引导 | 提示或跳过即停 |
