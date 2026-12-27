---
name: sdx-solution
description: >
  起草、比较和编写方案说明，核对系统分工与演进，按交付包移交 SOLUTION。
  触发：/sdx-solution、解决方案、交付包。
  分流：公司域划分 → sdx-domain-division；系统需求分析 → sdx-analysis。
  约束：仅 solution；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-solution

交付解决方案正文、版本链和交付包。

## 边界

| 负责 | 不负责 |
| --- | --- |
| SOLUTION 方案比较、系统分工、主数据与演进 | 不分配需求链中的 MVP |
| 按交付包移交 | 安装 Domains 技能 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 方案、校验与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

方案版本与需求链分别管理。不要求安装 Domains 技能，见[授权与停点](references/gates.md)。

## 产出

`SOLUTION-*.md`。脚本：`scripts/solution.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
