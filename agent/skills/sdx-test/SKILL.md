---
name: sdx-test
description: >
  基于 PRD 及可用的 ASD/FSD/DSD 交付 TDS，列明覆盖层级与盲区。
  触发：/sdx-test、测试设计、覆盖缺口。
  分流：详细设计 → sdx-design；执行测试 → 研发执行。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。不执行测试。
---

# sdx-test

只负责测试设计，不执行测试或授予发布许可。

## 边界

| 负责 | 不负责 |
| --- | --- |
| TDS 覆盖、用例与盲区 | 不执行测试 |
| 缺详设时限定需求覆盖 | 授予发布许可 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 覆盖声明、设计与校验
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须有 PRD。缺详设时列出盲区。执行证据与设计用例分开，见[授权与停点](references/gates.md)。

## 产出

`TDS-*.md`。脚本：`scripts/testing.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
