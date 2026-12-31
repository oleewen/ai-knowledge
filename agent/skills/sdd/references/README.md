# SDD 参考索引

## 公共机制

[门禁](gates.md) · [工作流](workflow.md) · [调用](invocation.md) · [委派](delegation.md) · [排障](gotchas.md)

## 六阶段

1. [识别目标](workflow.md#1-识别目标)
2. [框架选择](frameworks.md) · [ToSpec](frameworks/tospec.md) · [Spec Kit](frameworks/speckit.md) · [OpenSpec](frameworks/openspec.md) · [自定义](frameworks/custom.md)
3. [需求澄清](stages/requirements.md) · [追问](capabilities/clarification.md) · [规格](capabilities/specification.md)
4. [设计实现](stages/development.md) · [设计](capabilities/design.md) · [拆票](capabilities/tickets.md) · [编排](capabilities/orchestration.md) · [实施](capabilities/implementation.md) · [测试](capabilities/testing.md) · [审查](capabilities/review.md) · [影响分析](capabilities/impact-analysis.md) · [验收](capabilities/acceptance.md)
5. [交付归档](stages/delivery.md)
6. [复盘改进](workflow.md#6-复盘改进)

## 契约

| 何时读 | 入口 |
| --- | --- |
| 定位活动目录或委派工作区 | [工作区](contracts/workspace.md) |
| 查询进度、验收和交付或核对恢复线索 | [状态](contracts/state.md) |
| 发布或补录工单 | [工单](contracts/ticket.md) |
| 调度、认领或集成 | [执行](contracts/execution.md) · [Git](contracts/git.md) |
| 变更传播 | [修订](contracts/change.md) |
| 凭据遗失或异常释放 | [恢复](contracts/execution-recovery.md) |
| 留证、核验或重开 | [验收](contracts/acceptance.md) · [证据有效性](contracts/evidence.md) |
| 核对合并、清理、归档和中断恢复 | [操作契约](contracts/finish.md) |

## 工具

[本地命令](commands.md) · [项目配置](../scripts/lib/config.py)

## 旧任务兼容索引

[change-impact-analysis](tospec/change-impact-analysis.md) · [code-review](tospec/code-review.md) · [finish](tospec/finish.md) · [grilling](tospec/grilling.md) · [implement-spec](tospec/implement-spec.md) · [implement](tospec/implement.md) · [retro](tospec/retro.md) · [tdd](tospec/tdd.md) · [to-spec](tospec/to-spec.md) · [to-tickets](tospec/to-tickets.md) · [retro](capabilities/retro.md) · [交付](capabilities/delivery.md)
