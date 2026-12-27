---
name: kn-archive
description: >
  把已核验知识要点归入章节。触发：/kn-archive。分流：实体构建 → kn-build。约束：交接不自动推动下一阶段。
---

# kn-archive

把已核验要点归入章节，交接不自动构建。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 核对计划与授权后写章节；验收后结清对应要点 | 自动启动实体构建（→ kn-build）；缺实体阻断归档 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

交接不自动推动下一阶段。缺 Build 仍保持交接开放，见[授权与停点](references/gates.md)。

## 产出

已验收章节与开放交接。 脚本：`scripts/archive.py`。

[阶段知识交接与只读预览](references/workflow.md#阶段知识交接)。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
