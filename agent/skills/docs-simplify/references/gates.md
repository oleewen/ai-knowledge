# docs-simplify 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |
| [精简原则](../../../modules/core/writing/contracts/simplify.md) | 写作与去重口径 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 当前单元

一个文件、文件内已确认 hunk，或用户明确确认的多文件批次。批次作为一个单元，不拆成逐文件重复确认；批次外文件属于下一单元。

`S` 与恢复遵循[共享暂停契约](../../../modules/core/collaboration/contracts/unit-cycle.md#s暂停与恢复)；扩批须作为新单元另行确认。

## 写前追加字段

六项清单采用 [范围模板](../assets/docs-simplify-scope-ack-template.md)。补充：hunk 边界、排除类是否点名纳入、扩批清单、疑似 SSOT 候选与处置、双目标顺序。

用户已明确的参数和本单元写前授权沿用；revise 写后确认不自动等于 simplify 写前授权。协议内 simplify 遍不另开确认环。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 扩围；疑似重复删段/改引用 | 给结论、推荐与数字选项 |
| 非日期 C4 契约变更；双目标顺序未明 | 同上；确认前不执行 |
| 语义冲突及前文回改 | 按共享协议重开 |
| 无法核实真源或引用合法性 | 保留原文，停问该处置，不编造链接 |

## 原子性 / 失败停顿

- 未获写前 `C` 不写当前单元；意图变更按共享协议重开
- 范围外命中可报告，不修改、不自动纳入下一批
- 收敛后等待写后动作，不自动扩批；`F` 按共享协议先批确认剩余意图

## 典型语义问题（烤干）

约束是否丢失；角色/承诺是否变化；重复是否同一事实；链接与锚点是否仍有效。终检见 [quality-checklist.md](quality-checklist.md)。写后默认表见 [workflow.md](workflow.md#写后默认表)。
