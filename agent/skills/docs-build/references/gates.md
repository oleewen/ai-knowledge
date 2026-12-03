# docs-build 推进协议（binding）

共享契约：

- [intent-clarify.md](../../../references/intent-clarify.md)：写前六项澄清
- [unit-cycle-protocol.md](../../../references/unit-cycle-protocol.md)：`C/M/G/S/F`、单元推进与重开
- [grilling-skill.md](../../../references/grilling-skill.md)：写后烤干

误用分流见 [anti-patterns.md](anti-patterns.md)。

## 当前单元

一个视角批次、路径组或实体集合。前置：可用主 INDEX、已解析 DOC_DIR/知识层、明确批次与提取策略。

## 写前追加字段

公共六项之外：

- 范围：本轮视角、来源、预计新增/变更 ID；重命名另列全部引用影响
- 第 6 项路径：仓库根相对 `{DOC_DIR}/knowledge/{视角}/…/{ID}.md`、视角 `README.md`、可选报告，以及 **`{DOC_DIR}/INDEX-GUIDE.md` 第四章导航块**（INDEX 不在 knowledge 内）

未获写前 `C` 不写。扩大范围、改 ID 或改变重建策略须重新澄清。参数变化、跨批次依赖或多种修复方案 → 先给结论、推荐与数字选项。

## 必须停下

- 主 INDEX 缺失、输出路径不明或层职责冲突
- 实体/README 预检失败（不归并导航）
- 终检失败（不推进下一批）
- 校验失败或路径/语义不明

保留已写内容与失败清单；不得用批量覆盖或删除消错。脚本通过不能替代关系语义与证据核验。收敛后给 `C/M/G/S/F` 并停等；`S` 按 docs 语义族暂存当前单元。
