---
name: kn-tag
description: >
  维护 overview 关键词与摘录。触发：/kn-tag。分流：第三列提炼 → kn-extract。约束：用户选词；不改第三列。
---

# kn-tag

维护关键词、忽略词、行标记和摘录，不改第三列。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 关键词、忽略词、行标记和摘录；用户选词 | 第三列提炼（→ kn-extract）；把标记当事实 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

用户选词；不改第三列；候选发现不写词表，见[授权与停点](references/gates.md)。

## 产出

overview 受管附录与摘录。 脚本：`scripts/tag.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
