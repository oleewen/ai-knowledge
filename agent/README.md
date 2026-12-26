# `agent` 目录说明

`agent/` 是本仓库 AI 协作控制层（规则 / 协议 / 技能 / 共享运行入口），回答「如何协作与交付」，不是业务知识本体。  
全仓契约与地图见根 [AGENTS.md](../AGENTS.md)、[INDEX-GUIDE.md](../INDEX-GUIDE.md)。装机编排：[bootstrap.sh](../bootstrap.sh)。

## 结构导览

现行架构见 [Agent 模块化架构设计](DESIGN.md)。下表列出当前可用入口。

| 路径 | 用途 |
| --- | --- |
| [modules/core/engineering/contracts/CONVENTIONS.md](modules/core/engineering/contracts/CONVENTIONS.md) | 规则总入口与产出协议总表 |
| [modules/knowledge/README.md](modules/knowledge/README.md) | 知识语义 SSOT：层职责、关系、引用、联邦配置、overview 与 OKF |
| [modules/core/collaboration/contracts/README.md](modules/core/collaboration/contracts/README.md) | 协作执行 SSOT：流程路由、澄清、推进、烤干、待办与路径 |
| [skills/README.md](skills/README.md) | Slash 命令清单（权威） |
| [modules/core/foundation/scripts/](modules/core/foundation/scripts/) | docs-core / lib 真源 |
| [dev/](dev/README.md) | 仓库研发与维护 |
| [dev/testing/](dev/testing/) | 测试聚合、环境选择与断言 |

## 运行入口

元库无顶层 `scripts/`。源码运行使用领域包公开导出，安装由 agent-install 按清单分发。

| 需求 | 去读 / 执行 |
| --- | --- |
| docs-core / lib | [modules/core/foundation/scripts/](modules/core/foundation/scripts/) |
| 知识校验与联邦写入 | [校验](modules/knowledge/instance/cli/scripts/validate-knowledge.sh) · [写入](modules/knowledge/federation/federation-write.py) |
| 仓库维护 | [检查说明](dev/tooling/README.md) · [独立架构审计](dev/architecture/run.sh) |
| 测试环境 | [dev/testing/README.md](dev/testing/README.md) · [env.sh](dev/testing/env.sh) |
| 测试聚合 | [dev/testing/run.sh](dev/testing/run.sh) |
| 静态门禁 | [dev/testing/static-check.sh](dev/testing/static-check.sh) |
| 测试断言 | [dev/testing/test-core.sh](dev/testing/test-core.sh) |

```bash
bash agent/dev/testing/bootstrap-env.sh
bash agent/dev/testing/run.sh
bash agent/dev/testing/run.sh --quick
bash agent/dev/testing/run.sh --full
bash agent/dev/testing/static-check.sh
bash agent/dev/tooling/tools/validate-guide.sh --root . --output both --strict
bash agent/dev/architecture/run.sh
```

## 安装约定

### SDD 安装组合

按[任务路由](skills/routing.md)选择入口。仅使用 SDX 或 Knowledge 时无需选择 SDD。下表列出显式选择的技能，安装器按清单补齐模块。技能间调用不会自动安装配套命令，模块依赖字段只填直接使用的模块。

| 用途 | `--packages` 参数 | 预期运行包 |
| --- | --- | --- |
| 单技能示例 | `tdd` | 仅 tdd |
| 直接实施一张工单 | `implement,tdd,code-review` | 3 个技能及共享模块 |
| 编排多张工单 | `implement-spec,implement,tdd,code-review` | 4 个技能及共享模块 |
| 完整组合 | `grilling,to-spec,to-tickets,implement,implement-spec,tdd,code-review` | 7 个技能及共享模块 |

在仓库根用 Bash 5+ 预览，按表替换包名列表。可单独选择 [共享模块](modules/core/engineering/sdd/README.md) `core/engineering/sdd`，它没有用户命令。

```bash
bash agent/skills/agent-install/scripts/agent-install.sh --workspace "$HOME/workspaces" --agents codex --packages implement,tdd,code-review --dry-run
```

启动前核对所需技能与模块。缺项时先停止项目写入，列出缺项并给出对应组合的预览命令。切换前确认同名技能只有一个管理方，先在隔离目标验证复制安装，核对安装清单、精确锁与制品摘要。发现漂移时保留现场，按 `agent-repair` 核验恢复。用 `agent-upgrade` 预览升级，分别核对包版本、工作空间格式和上游提交，保留活动及归档 Feature 原文。

同步安装树 `scripts/` 时排除研发材料（`tests`、`test-core.sh`、评测与缓存等），规则见 [agent-install](skills/agent-install/scripts/agent-install.sh)。安装器从正式包生成共享脚本与兼容命令，无需复制 `dev/`。
