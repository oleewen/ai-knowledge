---
name: doc-simplify
description: >
  保持语义、约束和编号，改善结构与表达。表达修订保留事实和例外。
  触发：/doc-simplify、删冗余、压缩正文。
  分流：术语替换 → doc-revise；只读审查 → doc-review。
  约束：去重须先确认引用真源；不得越权改语义。
---

# doc-simplify

改善结构与表达，保留事实和例外。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 结构、冗余和已确认去重 | 术语链式替换（→ doc-revise） |
| 保留约束、例外和编号 | 未确认真源的跨文件去重 |
| 其他流程内局部精简复用 Writing | 另开第二个技能流程 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、精简与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供目标与拟改文本。表达修订保留事实和例外。去重前须确认引用真源，见[授权与停点](references/gates.md)。

## 产出

确认范围内的表达修订及保护核对。脚本：`scripts/simplify.py`。原则见 [simplify.md](../../modules/core/writing/contracts/simplify.md)。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
