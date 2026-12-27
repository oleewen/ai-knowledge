---
name: doc-merge
description: >
  以只读来源和既有目标构造合入计划，逐项记录采纳、跳过及冲突后只写已采纳项。
  触发：/doc-merge、把材料合入已有文档。
  分流：定向修订 → doc-revise；表达精简 → doc-simplify；只读审查 → doc-review。
  约束：源只读；不新建目标；写前复核基线。
---

# doc-merge

把只读来源合入已存在目标，只写经过确认的采纳项。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 合入计划、逐项决议、基线复核 | 新建缺失目标 |
| 只写已采纳项，保护未采纳内容 | 定向术语修订（→ doc-revise） |
| 源只读 | 表达精简（→ doc-simplify） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、合入与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供只读 source、已存在 target 和逐项决议。目标缺失时停止，不新建目标，见[授权与停点](references/gates.md)。

## 产出

合入计划、采纳清单和目标差异。脚本：`scripts/merge.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
