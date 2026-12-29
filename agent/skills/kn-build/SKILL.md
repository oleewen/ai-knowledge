---
name: kn-build
description: >
  从已核验计划或已归档事实构建实体。触发：/kn-build。分流：文档地图 → kn-index；图谱 → kn-ontology。约束：不推进扫描基线。
---

# kn-build

构建、更新、核对或撤回实体，不推进扫描基线。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 构建、定向更新、引用核对、撤回与删除 | 重建文档地图（→ kn-index）；重建图谱（→ kn-ontology） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

撤回和删除分别核权。不推进扫描基线，见[授权与停点](references/gates.md)。

## 产出

实体正文与授权范围内的实体导航块。 脚本：`scripts/build.py`。

[应用身份维护与分支预览](references/workflow.md#应用身份维护)。

[隔离候选章节的构建、只读复核与导出](references/workflow.md#隔离候选章节)。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
