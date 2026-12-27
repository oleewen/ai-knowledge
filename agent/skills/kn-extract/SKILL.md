---
name: kn-extract
description: >
  从文件、目录或内联资料形成候选增量。触发：/kn-extract。分流：联邦上行 → kn-distill。约束：保留无关候选；无须安装 Tag。
---

# kn-extract

从资料形成候选增量，经 Overview 消费词表。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 按命中批次更新候选；经 Overview 消费词表；保留无关候选 | 联邦槽位上行（→ kn-distill）；直接建实体 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

词表经 Overview 读取，不依赖 Tag。保留无关候选，见[授权与停点](references/gates.md)。

## 产出

overview 第三列候选增量。 脚本：`scripts/extract.py`。

**阶段知识交接**　旧代码只证明已核实的执行路径。按操作提取 AS，缺 APP、MS 或 AC 时留在候选区。阶段 FR 可多对多映射 FT 或带宿主的要求条目（如 FT-EXAMPLE#R1）。核实身份、范围及版本后复用 UC、BR。AC-001 等阶段验收编号不得作为应用能力 AC。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
