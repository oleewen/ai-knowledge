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
| [skills/README.md](skills/README.md) · [任务路由](skills/routing.md) | Slash 命令清单与意图分流 |
| [docs-core.sh](modules/core/foundation/scripts/lib/docs-core.sh) | docs-core / lib 真源 |
| [dev/](dev/README.md) | 仓库研发与维护 |
| [dev/testing/](dev/testing/) | 测试聚合、环境选择与断言 |

## 运行入口

元库无顶层 `scripts/`。源码运行使用领域包公开导出，安装由 agent-install 按清单分发。

| 需求 | 去读 / 执行 |
| --- | --- |
| docs-core / lib | [docs-core.sh](modules/core/foundation/scripts/lib/docs-core.sh) |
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

切换前确认同名技能只有一个管理方，先在隔离目标验证复制安装，核对安装清单、精确锁与制品摘要。发现漂移时保留现场，缺件时用 `agent-install` 重装原组合，事务中断先核验内部恢复结果。用 `agent-upgrade` 预览升级。

安装树以 `$HOME/.agents` 为根。传给安装入口的 `--home` 指向包含该树的隔离主目录。技能私有脚本留在技能内，共享命令直接使用下表的模块入口。工程总规范和 [Git 规范](modules/core/engineering/contracts/git.md) 由 `core/engineering/contracts` 发布，依赖 [Markdown 规范](modules/core/writing/contracts/documents/markdown.md) 所在的 `core/writing`。

| 原命令 | 公开入口 |
| --- | --- |
| validate-knowledge.sh | [知识校验](modules/knowledge/instance/cli/scripts/validate-knowledge.sh) |
| validate_knowledge.py | [Python 校验](modules/knowledge/instance/cli/scripts/validate_knowledge.py) |
| knowledge-evidence.py | [证据检查](modules/knowledge/instance/cli/scripts/knowledge-evidence.py) |
| validate-ontology.sh | [本体校验](modules/knowledge/ontology/cli/scripts/validate-ontology.sh)，生成另选 `knowledge/ontology/engine` |
| federation-link/docs-link.sh | [联邦建联](modules/knowledge/federation/docs-link.sh) |
| federation-write.py | [联邦写入](modules/knowledge/federation/federation-write.py) |
| function_labels.py | [归属标签](modules/sdx/architecture/labels.py) |
| upgrade-compat.py | [升级检查](modules/knowledge/distribution/upgrade-compat.py) |

```bash
bash "$HOME/.agents/modules/knowledge/instance/cli/scripts/validate-knowledge.sh" --json
python3 -B "$HOME/.agents/modules/sdx/architecture/labels.py" --docs-dir docs
```
