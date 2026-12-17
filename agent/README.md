# `agent` 目录说明

`agent/` 是本仓库 AI 协作控制层（规则 / 协议 / 技能 / 共享运行入口），回答「如何协作与交付」，不是业务知识本体。  
全仓契约与地图见根 [AGENTS.md](../AGENTS.md)、[INDEX-GUIDE.md](../INDEX-GUIDE.md)。装机编排：[bootstrap.sh](../bootstrap.sh)。

## 结构导览

目标架构与迁移边界见 [Agent 模块化架构设计](DESIGN.md)。下表列出当前可用入口。

| 路径 | 用途 |
| --- | --- |
| [modules/core/engineering/contracts/CONVENTIONS.md](modules/core/engineering/contracts/CONVENTIONS.md) | 规则总入口与产出协议总表 |
| [modules/knowledge/README.md](modules/knowledge/README.md) | 知识语义 SSOT：层职责、关系、引用、联邦配置、overview 与 OKF |
| [modules/core/collaboration/contracts/README.md](modules/core/collaboration/contracts/README.md) | 协作执行 SSOT：流程路由、澄清、推进、烤干、待办与路径 |
| [skills/README.md](skills/README.md) | Slash 命令清单（权威） |
| [modules/core/foundation/scripts/](modules/core/foundation/scripts/) | docs-core / lib 真源 |
| [dev/tooling/tools/](dev/tooling/tools/) | 校验 / 联邦 CLI |
| [dev/testing/](dev/testing/) | 测试聚合与断言 |

## 运行入口

元库无顶层 `scripts/`。Skill 优先加载 foundation / tooling；安装树（无 `modules/` / `dev/`）由 agent-install 将二者**物化**到目标树的 `scripts/`。

| 需求 | 去读 / 执行 |
| --- | --- |
| docs-core / lib | [modules/core/foundation/scripts/](modules/core/foundation/scripts/) |
| 校验 / 联邦 CLI | [dev/tooling/tools/](dev/tooling/tools/) |
| 测试聚合 | [dev/testing/run.sh](dev/testing/run.sh) |
| 测试断言 | [dev/testing/test-core.sh](dev/testing/test-core.sh) |

```bash
bash agent/dev/testing/run.sh --quick --no-integration
bash agent/dev/testing/run.sh --full --no-integration
bash agent/dev/tooling/tools/validate-link-reachable.sh
bash agent/dev/tooling/tools/forbidden-ref-outer.sh
```

## 安装约定

同步安装树 `scripts/` 时排除研发材料（`tests`、`test-core.sh`、评测与缓存等），规则见 [agent-install](skills/agent-install/scripts/agent-install.sh)。安装后物化 foundation 的 `docs-core.sh`/`lib/` 与 tooling 的 `tools/`，保证无 modules 的安装树可运行。
