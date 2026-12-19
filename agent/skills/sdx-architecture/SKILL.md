---
name: sdx-architecture
description: >
  基于已确认 PRD 分配应用和服务职责，交付 ASD 视图、规约分配表和设计快照。
  触发：/sdx-architecture、ASD、应用分工与提供方。
  分流：编写 FUNCTION → sdx-function-spec；详细设计 → sdx-design。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。正式 ASD 至少一份 FUNCTION。
---

# sdx-architecture

把已确认 PRD 转成可核验的 ASD 分配与设计快照。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 应用/服务主责、协作、提供方和消费方 | 编写 FUNCTION 正文（→ sdx-function-spec） |
| 设计快照；正式交付核验至少一份 FUNCTION | 实现级 API/DDL（→ sdx-design） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 分配、快照与交付
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须有同链已确认 PRD。单服务正式交付同样至少一份 FUNCTION。

## 产出

`ASD-*.md` 与设计快照。脚本：`scripts/architecture.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。
