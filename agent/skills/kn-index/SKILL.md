---
name: kn-index
description: >
  生成或更新 INDEX-GUIDE.md。触发：/kn-index。分流：实体 → kn-build；图谱 → kn-ontology。约束：保留实体区块；验收后才推进扫描基线。
---

# kn-index

生成或更新 INDEX-GUIDE，验收后才推进扫描基线。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 更新 INDEX-GUIDE 与扫描基线；保留实体区块；按目标选模板 | 实体构建（→ kn-build）；图谱（→ kn-ontology）；根入口（→ kn-agent） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

局部更新保留实体区块，验收通过后才推进扫描基线，见[授权与停点](references/gates.md)。

## 产出

目标 INDEX-GUIDE.md。 脚本：`scripts/index.py`。

隔离候选章节可运行 `python -B scripts/index.py chapters index --root "$LIB" --branch main --output "$OUT"`，只读返回完整校验后的本库身份、正反关系和派生差异。历史版本改用 `--commit "$SHA"`，上游可重复传 `--upstream "$OTHER@$SHA"`。需要落盘时走 kn-build 的章节构建。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
