# docs-merge 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)；合入规则见 [merge-spec.md](merge-spec.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/S/F`、批确认、前文保护、回改重开 |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。

## 当前单元与追加字段

当前单元 = 一个已存在 target 与本批 source 的一次合入计划（含 dry-run）。公共六项外补：

- source 类型及路径/正文，target 路径，正式或 dry-run 模式
- 落位摘要及未落位数；正式写前须为零
- 新增 A、更新 U、合计 N、无变更 D 与逐项决议状态
- 是否由 dry-run 转正式；源与目标是否仍匹配原计划基线

## 授权与停顿

逐项答复收口具体内容与冲突；决议齐备后，写前 `C` 授权将该版本计划写入当前单元。二者不能互相替代。已有有效确认沿用；dry-run 的 `C` ≠ 正式写入授权。

| 情况 | 处理 |
| --- | --- |
| 参数歧义、未落位、冲突未决 | 先列结论、推荐与数字选项 |
| 范围变化或基线改变 | 重核受影响计划与授权 |
| 清单流转 / 项内冲突 | 见 [合入规范 §6](merge-spec.md#6-逐项提问确认新增--更新) |

`F` 依共享协议批确认剩余意图，不能默认采纳尚无决议的合入项；`S` 遵循[共享暂停契约](../../../modules/core/collaboration/contracts/unit-cycle.md#s暂停与恢复)。收敛后停等，不能自动换 target 或追加 source。

## 写后与失败

写后默认表见 [workflow.md](workflow.md#写后默认表)。预览与正式都必须烤干。候选内容、并发修改、失败恢复和源只读按 [合入规范 §7](merge-spec.md#7-落盘) 执行。不得将「要求原子写回」表述成未经工具验证的原子性保证。
