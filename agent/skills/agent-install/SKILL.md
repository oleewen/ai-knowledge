---
name: agent-install
description: >
  安装本仓 Agent 组件，按锁复现，或重装原组合补齐缺件。
  触发：/agent-install、安装本仓模块或技能、按锁复现组合。
  分流：追随正式版 → agent-upgrade；卸载 → agent-remove；知识库初始化 → kb-install。
  约束：默认只读预览，降级须另行确认；不写工程 .docsconfig。
---

# agent-install

**第二版安装预览**

使用 `scripts/agent-install.sh preview --home PATH`，或用 `python3 -IB scripts/install.py preview` 传入相同参数。开发和测试仅用隔离目标。用户主动要求从仓库源码安装到真实主目录时，预览和执行均须带 `--activate-home`。第二版预览失败时停止，不回退到旧命令。

- 源码默认识别自身元库，也可用 `--meta REPO`。用 `--packages kn-ontology,core/writing` 选择包，省略时使用默认技能和公共根。重装时选原组合，逐项核对版本、依赖、受影响的技能、保护项和链接。降级须另获明确同意，并通过同轮 Full 与 Integration 回归。
- 外部技能单独用 `--from PATH`。只读核查来源和每个选中技能的指令、可执行文件、安装脚本与 CLI 制品，记录网络去向、文件读写、权限及风险。预览提示仅供定位，不能代替全文审查。不得运行来源代码。核实 CLI 版本与摘要，说明将写入的独立 Python 环境、启动器和链接。
- 向用户展示所选来源、目标、依赖、文件动作、归属和审核结论。无法核实则停下。明确授权须绑定本次预览摘要，内容、目标或动作变化须重新审核。外部技能仅在独立审核完成且用户批准后，使用 `apply --from PATH --home PATH --reviewed --approve DIGEST` 执行，摘要取自本次预览的 `approval`。外部来源不进入官方升级。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 新增安装、按锁复现、预览与归属核对 | 升级已装本仓组件或第三方技能（→ agent-upgrade） |
| 重装原组合补齐缺件与断链 | 离线卸载（→ agent-remove） |
| 预览计划、实跑授权、产物校核 | 知识库初始化（→ kb-install）；在安装副本内跑研发测试 |

来源与目标规则仍见 [parameters.md](references/parameters.md)。包级预览调用 [install.py](scripts/install.py)。

## 最短路径

1. [gates.md](references/gates.md) — 写盘授权与失败边界
2. [workflow.md](references/workflow.md) — 主线、预览、校核、脚本调用
3. [parameters.md](references/parameters.md) — 参数与来源选择
4. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

沿用已给来源、目标主目录和包选择。历史布局仅提示。按[授权与停点](references/gates.md)核对预览、批准摘要和回归结果。

## 产出

目标环境中的新增包、精确锁与归属记录。包级调用：`python3 -B scripts/install.py preview|apply ...`。

## 评测 / 脚本

安装入口为 `scripts/agent-install.sh`，包级操作见 `scripts/install.py`。源码测试 `tests/test_install_v2.py`。行为用例 `evals/evals.json`，路由样本 `evals/routing.json`。
