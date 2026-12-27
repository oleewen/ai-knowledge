---
name: kn-agent
description: >
  消费已落盘 INDEX-GUIDE，分别维护根 README.md 与 AGENTS.md。触发：/kn-agent。分流：重建文档地图 → kn-index。约束：缺索引时交接，不代写索引。
---

# kn-agent

消费已落盘索引，分别维护根 README 与 AGENTS。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 分别维护根 README 与 AGENTS；消费已落盘索引；缺索引时交接 | 重写 INDEX-GUIDE（→ kn-index）；实体构建（→ kn-build）；代写索引 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

缺索引时交接 kn-index，不代写索引，见[授权与停点](references/gates.md)。

## 产出

目标仓根 README.md / AGENTS.md。 脚本：`scripts/agent.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
