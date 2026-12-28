---
name: agent-install
description: >
  在指定环境安装本仓 Agent 组件或按锁复现，不改变已装版本。
  触发：/agent-install、安装本仓模块或技能、按锁复现组合。
  分流：已装组件变版 → agent-upgrade；恢复缺失资源 → agent-repair；卸载 → agent-remove；知识库初始化 → kb-install。
  约束：默认 dry-run；轻流程 C/M/S/F；安装不升级；不写工程 .docsconfig。
---

# agent-install

**第二版隔离预览**

使用 `scripts/agent-install.sh preview --home PATH`，或用 `python3 -IB scripts/install.py preview` 传入相同参数。仅在隔离环境中验证，正式执行关闭。第二版预览失败时停止，不回退到旧命令。

- 源码默认识别自身元库，也可用 `--meta REPO`。用 `--packages name,core/writing` 选择包，省略时使用默认技能和公共根。重装时选原组合，逐项核对版本、依赖、受影响的技能、保护项和链接。降级须另获明确同意，并通过同轮 Full 与 Integration 回归。
- 外部技能单独用 `--from PATH`。只读核查来源和每个选中技能的指令、可执行文件、安装脚本与 CLI 制品，记录网络去向、文件读写、权限及风险。预览提示仅供定位，不能代替全文审查。不得运行来源代码。核实 CLI 版本与摘要，说明将写入的独立 Python 环境、启动器和链接。
- 向用户展示所选来源、目标、依赖、文件动作、归属和审核结论。无法核实则停下。明确授权须绑定本次预览摘要，内容、目标或动作变化须重新审核。外部来源不进入官方升级。

**旧版兼容入口**

默认 `--scope=a` 安装全部运行模块、默认技能和 CLI。`s` 选择技能，`m` 需指定模块包名，`c` 选择 CLI。发布技能须显式选择。已装包的版本变化不在本入口处理。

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

沿用已给来源、目标环境和包选择。先预览，对照 gates 获实跑 `C` 后再写入。即使局部安装也须核对全局历史迁移。真实迁移须人工明确授权，仅有旧项变更时追加 `--approve-migration <摘要>`。新装和无迁移重装无需该参数。见[授权与停点](references/gates.md)。

## 产出

目标环境中的新增包、精确锁与归属记录。包级调用：`python3 -B scripts/install.py preview|apply ...`。

## 评测 / 脚本

安装入口为 `scripts/agent-install.sh`，包级操作见 `scripts/install.py`。源码测试 `tests/test_skill_package.py`。行为用例 `evals/evals.json`，路由样本 `evals/routing.json`。
