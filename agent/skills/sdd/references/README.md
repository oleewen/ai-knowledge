# SDD 参考索引

## 公共机制

[门禁](gates.md) · [工作流](workflow.md) · [调用](invocation.md) · [委派](delegation.md) · [排障](gotchas.md)

## 六阶段

1. [识别目标](workflow.md#1-识别目标)
2. [框架选择](frameworks.md) · [ToSpec](frameworks/tospec.md) · [Spec Kit](frameworks/speckit.md) · [OpenSpec](frameworks/openspec.md) · [自定义](frameworks/custom.md)
3. [需求澄清](stages/requirements.md) · [追问](tospec/grilling.md) · [规格](tospec/to-spec.md)
4. [设计实现](stages/development.md) · [拆票](tospec/to-tickets.md) · [编排](tospec/implement-spec.md) · [实施](tospec/implement.md) · [测试](tospec/tdd.md) · [审查](tospec/code-review.md) · [影响分析](tospec/change-impact-analysis.md)
5. [交付归档](stages/delivery.md) · [收尾](tospec/finish.md)
6. [复盘改进](tospec/retro.md)

## 执行能力

[澄清](capabilities/clarification.md) · [规格](capabilities/specification.md) · [设计](capabilities/design.md) · [工单发布](capabilities/tickets.md) · [动态排程](capabilities/orchestration.md) · [逐票实施](capabilities/implementation.md) · [Git 契约](contracts/git.md) · [增量修订](contracts/change.md) · [分层验证](capabilities/testing.md) · [独立审查](capabilities/review.md) · [影响分析](capabilities/impact-analysis.md) · [交付](capabilities/delivery.md) · [复盘](capabilities/retro.md)

## ToSpec 阶段预设

[调用策略](frameworks/tospec.md) · [阶段交接](workflow.md)

## ToSpec 契约

| 何时读 | 入口 |
| --- | --- |
| 定位活动目录或委派工作区 | [工作区](contracts/workspace.md) |
| 查询进度、验收和交付或核对恢复线索 | [状态](contracts/state.md) |
| 发布或补录工单 | [工单](contracts/ticket.md) |
| 调度、认领或恢复 | [执行](contracts/execution.md) |
| 留证、核验或重开 | [验收](contracts/acceptance.md) · [证据有效性](contracts/evidence.md) |
| 核对合并、清理、归档和中断恢复 | [操作契约](contracts/finish.md) |

## 工具

[本地命令](commands.md) · [项目配置](../scripts/lib/config.py)
