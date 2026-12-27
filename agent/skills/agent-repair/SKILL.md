---
name: agent-repair
description: >
  按既有基线修复受管环境中的缺失资源与失效入口，修复不换版本。
  触发：/agent-repair、修复 Agent 安装树、恢复缺失受管文件。
  分流：首次安装 → agent-install；改变版本 → agent-upgrade；卸载 → agent-remove。
  约束：默认 dry-run；只修受管缺失项；手改文件停写；轻流程 C/M/S/F。
---

# agent-repair

把受管环境恢复到已记录基线，不借修复升版。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 核对既有归属并恢复缺失受管文件 | 安装新包（→ agent-install） |
| 预览修复范围并在授权后写回原版本 | 升级或更换来源（→ agent-upgrade） |
| 保留手改与未受管文件 | 卸载组件（→ agent-remove） |

## 最短路径

1. [gates.md](references/gates.md) — 修复授权与停写
2. [workflow.md](references/workflow.md) — 预览、修复与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供来源、环境和已安装包名。来源已离开原版本时拒绝修复，不改用新版本。先预览再授权写入，见[授权与停点](references/gates.md)。

## 产出

恢复后的原版本文件与不变的锁。脚本：`scripts/repair.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
