---
name: agent-install
description: >
  在指定环境安装本仓 Agent 组件或按锁复现，不改变已装版本。
  触发：/agent-install、安装本仓 rules/skills、按锁复现组合。
  分流：已装组件变版 → agent-upgrade；恢复缺失资源 → agent-repair；卸载 → agent-remove；知识库初始化 → kb-install。
  约束：默认 dry-run；轻流程 C/M/S/F；安装不升级；不写工程 .docsconfig。
---

# agent-install

把尚未安装的本仓 Agent 包装入目标环境。已装包的版本变化不在本入口处理。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 新增安装、按锁复现、预览与归属核对 | 升级已装本仓组件或第三方技能（→ agent-upgrade） |
| 写入实体树与 IDE 链接 | 修复缺失文件（→ agent-repair）；卸载（→ agent-remove） |
| 预览计划、实跑授权、产物校核 | 知识库初始化（→ kb-install）；在安装副本内跑研发测试 |

实体树与 IDE 链接规则仍见 [parameters.md](references/parameters.md)。包级预览调用 [install.py](scripts/install.py)。

## 最短路径

1. [gates.md](references/gates.md) — 写盘授权与失败边界
2. [workflow.md](references/workflow.md) — 主线、预览、校核、脚本调用
3. [parameters.md](references/parameters.md) — 参数与平台适配
4. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

沿用已给来源、目标环境和包选择。先预览，对照 gates 获实跑 `C` 后再写入。已装包再次安装会被拒绝，须改走升级或修复，见[授权与停点](references/gates.md)。

## 产出

目标环境中的新增包、精确锁与归属记录。包级调用：`python3 -B scripts/install.py preview|apply ...`。

## 评测 / 脚本

运行时脚本：`scripts/install.py`；旧入口套件仍跑 `scripts/agent-install.sh`。源码测试 `tests/test_skill_package.py`。行为用例 `evals/evals.json`，路由样本 `evals/routing.json`。
