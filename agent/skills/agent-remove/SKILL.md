---
name: agent-remove
description: >
  按归属卸载已选根包，保留仍被其他根包使用的共享依赖和未受管文件。
  触发：/agent-remove、卸载 Agent 组件、移除受管包。
  分流：修复缺失 → agent-repair；升级 → agent-upgrade；安装 → agent-install。
  约束：默认 dry-run；只卸载显式根包；共享依赖保留；轻流程 C/M/S/F。
---

# agent-remove

卸载用户点名的根包。共享依赖留给剩余组合。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 预览卸载范围、共享保留项和残留 | 安装或升级（→ agent-install / agent-upgrade） |
| 授权后移除根包及其不再被引用的资源 | 修复缺失文件（→ agent-repair） |
| 保护未受管文件与其他平台资源 | 删除用户本地定制 |

## 最短路径

1. [gates.md](references/gates.md) — 卸载授权与共享保护
2. [workflow.md](references/workflow.md) — 预览、卸载与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

只能卸载显式安装的根包。共享依赖不得随单根包删除。先预览再授权写入，见[授权与停点](references/gates.md)。

## 产出

卸载后的剩余组合、锁与归属。脚本：`scripts/remove.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
