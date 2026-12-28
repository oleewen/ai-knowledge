---
name: kb-publish
description: >
  发布四层知识库版本，发布点由来源、日期版本和完整提交共同定位。
  触发：/kb-publish、四层版本发布、同日重发。
  分流：消费库对齐 → kb-upgrade；本地组合发行 → agent-publish。
  约束：默认预览；同日重发可选；不能唯一确定时先确认；保留 docs-publish 标记。
---

# kb-publish

统一四层 `DESIGN.md` 发布版本，并保留可按提交区分的发布点。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 校验四层版本并预览发布计划 | 消费库升级（→ kb-upgrade） |
| 同日重发按提交区分 | 远端推送或打 Tag |
| 保留 `docs-publish: version yyyy.MMdd.N` | Agent 组合发行（→ agent-publish） |

## 最短路径

1. [gates.md](references/gates.md) — 确认、授权与停写
2. [workflow.md](references/workflow.md) — 预览、发布与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供元库根和目标日期版本。同日多个发布点不能唯一确定时先确认完整提交。本技能不推送远端，见[授权与停点](references/gates.md)。

## 产出

四层一致的 `version` 与发布标记。脚本：`scripts/publish.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
