---
name: kn-ontology
description: >
  管理模型、校验、构建派生图谱和查询。触发：/kn-ontology。分流：实体正文 → kn-build。约束：查询发现索引缺失不得自行转为构建。
---

# kn-ontology

按操作管理模型、校验、构建图谱或查询。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 模型、只读校验、图谱构建、查询 | 改实体正文（→ kn-build）；改文档地图（→ kn-index） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

查询发现索引缺失，报告缺口，不得自行转为构建。校验通过不授予持久化权限，见[授权与停点](references/gates.md)。

## 产出

模型、校验报告、派生库或查询结果。 脚本：`scripts/ontology.py`。

隔离候选章节可运行 `python -B scripts/ontology.py chapters query --id "$ID" --root "$LIB" --branch main --output "$OUT"`。用完整身份查询。可将 `query --id "$ID"` 换为 `validate` 或 `export`，用 `--commit "$SHA"` 替换分支以读取历史。与 kn-build 共用 `--upstream 路径@完整提交` 和 `--source 名称=本地仓根`。结果来自同版章节与绑定证据，`changed` 列出差异。导出前须通过完整校验且派生差异为空。三项操作均不改库。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
