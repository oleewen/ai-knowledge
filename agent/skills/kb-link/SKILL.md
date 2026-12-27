---
name: kb-link
description: >
  查看或只读检查联邦关系；建联、换父、注销、消费登记、槽位修复、链接改写、续办和回滚分别授权。
  触发：/kb-link、建联、换父、注销、槽位检查、消费登记。
  分流：知识库初始化 → kb-install；内容升级 → kb-upgrade。
  约束：查看与检查只读；检查不自动修复；每项写入单独授权。
---

# kb-link

管理归属、消费登记、槽位检查与修复。检查只报告，不自动修复。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 只读查看与检查联邦关系 | 初始化知识库（→ kb-install） |
| 按动作分别授权写入 | 检查时自动修复槽位 |
| 续办与显式回滚分别授权 | 内容升级（→ kb-upgrade） |

## 最短路径

1. [gates.md](references/gates.md) — 只读检查与分项授权
2. [workflow.md](references/workflow.md) — 查看、检查与授权写入
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

查看和检查不授予修复。建联、换父、注销、消费登记、槽位修复、链接改写、续办和显式回滚须使用对应授权名，见[授权与停点](references/gates.md)。

## 产出

只读检查报告，或经单独授权后的联邦写入结果。脚本：`scripts/link.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
