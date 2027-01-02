# SDD 参考索引

## 公共机制

[门禁](gates.md) · [工作流](workflow.md) · [调用](invocation.md) · [委派](delegation.md) · [排障](gotchas.md) · [旧偏好停用提示](frameworks/custom.md)

## 六阶段

此处仅供维护时核对文件清单。运行时路由见[工作流](workflow.md)，保留[识别目标](workflow.md#1-识别目标)和[复盘改进](workflow.md#6-复盘改进)定位。

- 框架声明与适配 · [框架选择](frameworks.md) · [ToSpec](frameworks/tospec.md) · [Spec Kit](frameworks/speckit.md) · [OpenSpec](frameworks/openspec.md)
- 阶段判断与停点 · [需求澄清](stages/requirements.md) · [设计实现](stages/development.md) · [交付归档](stages/delivery.md)
- 方法与质量 · [追问](capabilities/clarification.md) · [规格](capabilities/specification.md) · [设计](capabilities/design.md) · [拆票](capabilities/tickets.md) · [编排](capabilities/orchestration.md) · [实施](capabilities/implementation.md) · [测试](capabilities/testing.md) · [审查](capabilities/review.md) · [影响分析](capabilities/impact-analysis.md) · [验收](capabilities/acceptance.md)

## 契约

| 何时读 | 入口 |
| --- | --- |
| 定位活动目录或委派工作区 | [工作区](contracts/workspace.md) |
| 查询进度、验收和交付或核对恢复线索 | [状态](contracts/state.md) |
| 预览、发布或补录工单 | [工单](contracts/ticket.md) |
| 快速实现 | [Git](contracts/git.md) |
| 单票或简单串行 | [执行与认领](contracts/execution.md) · [基线](contracts/execution.md#建立基线) · [释放](contracts/execution.md#释放与历史核查) · [Git](contracts/git.md) |
| 复杂并行另读 | [排程](contracts/scheduling.md) · [工作树与试合并](contracts/git.md#工作树与试合并) |
| 变更传播 | [修订](contracts/change.md) |
| 任务暂停、恢复、凭据遗失或异常释放 | [恢复](contracts/execution-recovery.md) |
| 仅验收 | [材料与判定](contracts/acceptance.md) |
| 留证、复用或补录 | [证据有效性](contracts/evidence.md) |
| 归档预检或执行 | [归档](contracts/finish.md#归档) |
| 交付后清理失败 | [清理重试](contracts/evidence.md#临时证据清理) |
| 核对合并、清理、归档和中断恢复 | [操作契约](contracts/finish.md) |
| 已完成需求的显式组合复盘 | [复盘说明](contracts/retro.md) |

## 来源

预设方法参考 `mattpocock/skills@0cf239c83ccd814b53e8d526dd7bef0e9a49aca3`，保留 MIT 许可与版权声明（`../LICENSE`）。实际能力以现场入口为准。

## 工具

[本地命令](commands.md) · [项目配置](frameworks.md#新任务)
