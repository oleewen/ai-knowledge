---
name: docs-merge
description: >
  将源文件或内联文本合入已存在 Markdown 的 H2/H3 章节。
  触发：/docs-merge、把材料合并进文档、合入指定章节及处理章节合并冲突。
  分流：overview 第三列关键词提炼 → docs-extract；正文精简 → docs-simplify；术语替换 → docs-revise。
  约束：源只读；不新建目标；逐项确认后写前 C；dry-run 授权≠正式写入。
---

# docs-merge

将材料放进目标文档合适的章节，只写经过确认的增量。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `<source> <target> [--dry-run]`；按 H2/H3 落位合入；逐项确认冲突 | overview 第三列提炼（→ docs-extract） |
| 新增/更新清单；一次写回已采纳项；源只读 | 正文精简（→ docs-simplify）；术语链替换（→ docs-revise） |
| 基线复核与并发保护 | 新建目标文件；完全重复内容当更新；边确认边写 |

明确位置参数按顺序解析；缺参或语义冲突才问。仅目标文件名含 overview 不构成分流依据。

## 最短路径

1. [gates.md](references/gates.md) — 单元、授权、停顿
2. [workflow.md](references/workflow.md) — 参数、执行顺序、写后默认表
3. [merge-spec.md](references/merge-spec.md) — 切块、落位、去重、逐项确认、落盘
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口 source、已存在单个 `.md` target、正式或 `--dry-run`。正式写入须落位明确、写前 `C` 与逐项决议齐备。dry-run 转正式须重新取得正式写前 `C`。写前复核源/目标与计划基线一致。

## 产出

预览：合入计划与变更清单。正式：目标差异、采纳/跳过结果及验证证据。无增量时报告无变更。

```text
/docs-merge ./notes/snippet.md ./docs/guide.md --dry-run
```

## 评测

用例 [evals.json](evals/evals.json)；判分 [grader.md](agents/grader.md)；跑法 [evaluation.md](references/evaluation.md)。维护：`python3 -B -m unittest discover -s tests -v`（技能目录内）。无运行时 scripts。
