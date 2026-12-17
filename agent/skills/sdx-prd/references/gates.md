# sdx-prd 推进协议（binding）

本文件只绑定 PRD 特有对象与停点；参数、路径和写后默认表见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享契约

| 时机 | 真源 |
| --- | --- |
| 写前目标、范围、缺口与授权 | [modules/core/collaboration/contracts/clarify.md](../../../modules/core/collaboration/contracts/clarify.md) |
| `C/M/G/F`（无 `S`）、批量补齐与前文重开 | [modules/core/collaboration/contracts/unit-cycle.md](../../../modules/core/collaboration/contracts/unit-cycle.md) |
| 写后烤干与受众质检 | [modules/core/collaboration/contracts/grilling.md](../../../modules/core/collaboration/contracts/grilling.md) |

沿用会话中已明确的参数、范围与授权；缺口和范围变化才需补充确认。只读评审不进入写入推进环。

## 当前段

`PRD-{IDEA-ID}-{N}.md` 的一个章节、子章节，或 §4 / §5 / §10 内单个 `UC` / `US` / `AC/NAC`。

## 技能追加澄清字段

- FEATURE 的目标 MVP 及本段所承接的 FR、BR
- 目标系统/应用库、`IDEA-ID`、`N` 和实际输出路径
- `depth`、本轮起始段与修改范围；已有文档须指出应保留内容

## 必须停下

| 问题 | 典型触发 |
| --- | --- |
| 产品承诺 | 目标、范围、MVP、优先级、风险或取舍变化 |
| 角色与行为 | 角色冲突、流程主干变化、用例边界或故事拆分变化 |
| 验收口径 | AC/NAC、指标、术语与上游或前文不一致 |
| 缺可对齐 FEATURE/MVP、目标路径不明或当前段未决语义冲突 | 先补证据；当前段未收敛不自动推进 |

## 前文回改

MVP 切分失真、角色定义冲突、流程主干变化或验收口径变化影响已确认内容时，按共享重开协议处理，不把前文修复算作当前段自动通过。`F` 默认保留已确认前文；用户明确要求重写时按实际授权重开，不改变 `F` 本身的含义。
