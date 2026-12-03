# 替换映射与范围用语

## 替换简写

明确表示替换时，`a - b`、`a > b`、`a 2 b` 均为 `a` 改为 `b`。去除分隔符两侧空白，保留词内内容。

多个分隔符、空值或语义不明时，请用户用引号或自然语言明确旧值、新值；不把比较表达式或命令重定向默认解析为替换。

## 范围用语

- **主目标**：用户锁定的首要文件。
- **关联候选**：引用或关键词命中，尚需确认同概念与写入范围的文件。
- **关联批次**：已确认可写的一组关联文件。
- **仅本文件**：关闭关联扩展；检索与写入边界见 [gates.md](gates.md)。

## 设计原则

- **按概念改**：依据上下文确认同义；检索命中只作候选 — [related-doc-discovery](related-doc-discovery.md)、[semantic-keyword-discovery](semantic-keyword-discovery.md)。
- **按单元推进**：范围、许可、停顿集中于 [gates.md](gates.md)；操作集中于 [workflow.md](workflow.md)。
- **按证据验收**：事实核实、实际 diff 和覆盖限制见 [quality-checklist.md](quality-checklist.md)。

整篇结构与去重由 docs-simplify 负责；本技能的 hunk 精简遵循共享推进协议。
