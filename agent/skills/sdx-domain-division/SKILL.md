---
name: sdx-domain-division
description: >
  划分公司业务域，维护 DOMAIN-MAP 与 DOMAIN，核对范围、协作、重叠和缺口。
  触发：/sdx-domain-division、公司域架构、价值链与业务域归属梳理。
  分流：单解决方案交付包 → sdx-solution；系统/应用需求分析 → sdx-analysis。
  约束：仅 company；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-domain-division

围绕已有知识证据维护业务域划分与 DOMAIN 文件。

## 边界

| 负责 | 不负责 |
| --- | --- |
| DOMAIN-MAP 与 DOMAIN 的全局划分和单域维护 | 不代写知识实体 |
| 核对范围、协作、重叠和缺口 | 代写 SOLUTION/ANALYSIS |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 划分、校验与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须确认 company 层与已有领域证据。新知识实体交知识生产流程，见[授权与停点](references/gates.md)。

## 产出

`DOMAIN-MAP.md` 与 `DOMAIN-{BD-ID}.md`。脚本：`scripts/divide.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
