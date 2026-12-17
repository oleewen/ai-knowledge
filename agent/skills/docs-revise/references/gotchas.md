# docs-revise 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；停点见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 明确范围仍反复追问 | 复用会话已确认单元；变化才重新收口 — [gates](gates.md) |
| 同名文件误同步 | 解析实际链接目标，再判断入站引用 — [related-doc-discovery](related-doc-discovery.md) |
| 旧词清零误伤 | 历史引文、异义用法、API/配置键可能应保留 — [semantic-keyword-discovery](semantic-keyword-discovery.md) |
| 只改标题忘回链 | 标题文本可能决定 slug，纳入受影响引用检查 |
| 评测假通过 | 「仅本文件」不能证明工具未搜全库；核轨迹与 diff — [evaluation](evaluation.md) |
| 未收敛就开下一批 | 单单元；等 `C/M/G/S/F` |

烤干与 simplify 遍的次数、豁免及停顿只按 [共享推进协议](../../../modules/core/collaboration/contracts/unit-cycle.md)。
