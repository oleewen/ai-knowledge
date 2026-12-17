# docs-agent 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 当前单元

单个根入口文件：`README.md` 或 `AGENTS.md`。`output=both` 默认 README → AGENTS，一次只处理一个。

## 写前追加字段

公共六项之外必须收口：

- 写入策略：`merge` / `overwrite` / 待确认
- Index 锚点：本轮 `INDEX-GUIDE.md` 相对路径

未获写前 `C` 不得写入。当前单元烤干收敛后等待 `C/M/G/S/F`；不得自动推进第二文件。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| `create`/`update` 或覆盖边界不清 | 给结论、推荐与数字选项 |
| README 与 AGENTS 职责分工需改变 | 同上；对齐 [three-file-spec](three-file-spec.md) |
| `output=both` 但用户只明确一个文件 | 确认范围后再写 |
| 保留现有正文、链接或命令的口径不清 | 先问后改 |
| 找不到落盘 Index | 停转 `/docs-indexing`；不猜结构 — [execution-spec](execution-spec.md) |
| 当前单元未收敛 | 不自动推进 |

## Index 边界

按 [execution-spec.md](execution-spec.md) 查找落盘 Index；找不到 → 停转 `/docs-indexing`。本技能只消费 Index，不重写其正文。
