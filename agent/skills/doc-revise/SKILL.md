---
name: doc-revise
description: >
  按指定问题、术语映射或关联关系定向修订。检索许可不等于写入许可。
  触发：/doc-revise、术语统一、定向纠错、关联同步。
  分流：表达精简 → doc-simplify；领域事实 → kn-build；只读审查 → doc-review。
  约束：关联文件只作候选；主文与关联分批验收。
---

# doc-revise

在确认范围内定向修订，检索不扩大写入授权。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 指定问题、术语映射、关联候选 | 整篇结构精简（→ doc-simplify） |
| 主文、关联文件和回链分批 | 领域事实变化（→ kn-build） |
| 检索许可与写入许可分离 | 把检索范围当成写入范围 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 检索、分批与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供意图、主文件和改动映射。检索许可不等于写入许可。领域事实变化移交主责技能，见[授权与停点](references/gates.md)。

## 产出

已授权批次的差异、候选清单和未处理项。脚本：`scripts/revise.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
