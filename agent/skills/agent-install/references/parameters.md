# agent-install 参数

> CLI / 过滤 / 平台适配 SSOT。主线见 [workflow.md](workflow.md)；授权见 [gates.md](gates.md)。

以 [脚本](../scripts/agent-install.sh) `--help` 为 CLI 真源。示例按 `meta / scope / target / agents / workspace / dry-run` 排列，解析不限制顺序。

| 参数 | 含义与默认值 |
| --- | --- |
| `--meta PATH` | 含 `agent/` 的元库根。源码入口默认本仓；有 `--from` 时不自动绑本仓。安装副本在无 `--from` 时须显式指定 |
| `--scope SCOPE` | `a` 全部（含 CLI）；`r` rules；`s` skills；`sh` scripts；`c`/`cli` 为 IDE 固定 venv CLI；`k`/`knowledge` 为 knowledge + references。默认 `a`。元库/`--from` 仅按所选分类校验 |
| `--from PATH` | 追加或独立安装源（可重复，**只接受路径**）。可为元库根（含 `agent/`）、`agent/` 树、单分类目录、`cli/` 或单 CLI 包（`install.yaml`+`pyproject.toml`）、单技能根（含 `SKILL.md`）、或多技能父目录。按 `--scope` 安装 |
| `--target PATH` | IDE 软链父目录，默认 `$HOME`；不改变实体树位置 |
| `--agents LIST` | `cursor`、`codex`、`claude`、`trae`、`kiro`、`workbuddy`，逗号或空格分隔；`a`/`all` 单独表示全部。优先级：显式值、`AGENTS_OPT`、默认 `cursor,codex,claude` |
| `--workspace PATH` | 写入 `$HOME/.agents/configs` 的工作区路径；省略时按下文推断 |
| `--dry-run` | 只输出计划，不创建目录、配置、备份或链接；显式 `--packages` 时输出精确版本、来源、目标路径、清单摘要和运行制品摘要 |
| `--packages LIST` | 选择源（逗号分隔）；token 能解析为已有目录时按路径处理，否则按包名处理。一次调用只给一个 `--packages`，不能混用路径与包名。缺根包或依赖清单、无解或冲突时在任何目标写入前失败 |
| `--packages-file PATH` | 执行固定预览计划（只收包名）；再次核对清单与制品摘要，失配零写入；计划里显式列出的 `agent-publish`/`kb-publish` 照常执行 |
| `--lock PATH` | 校验 `manifest.lock` 的精确版本、清单摘要和运行制品摘要（只收包名）；失配零写入 |

有值选项均支持 `--key=value`。空值、缺值、未知参数及无效枚举必须在写盘前报错。

冻结入口：`AGENT_INSTALL_PACKAGES`、`--packages-file`、`--lock` 与 [install.py](../scripts/install.py) 的 `--packages` 继续只接受包名，收到路径 token 即零写入失败；固定计划是显式选择，计划里已列出的发布技能不被默认排除过滤。

`--from` 可单独使用（不必 `--meta`）。`scope=s` 只要求源提供 skills；`scope=c` 要求 CLI 源；`scope=a` 要求源覆盖全部所选分类，且含 `docs-core.sh`。`--meta` 与 `--from` 可同时用：先装元库，再叠加 `--from`。

### CLI 与 skill 依赖

- CLI 装到 `~/.{ide}/cli/<name>`（venv + `pip install`），不进 `~/.agents`。
- 每个 CLI 包需 `install.yaml`（`packages:` 相对路径列表）与 `pyproject.toml`。
- Skill 在 `SKILL.md` frontmatter 声明 `cli: [name, …]`；`--scope=s` 装 skill 时自动解析并安装这些 CLI。
- `scope=a`/`c` 还会注册源树 `agent/cli/*/install.yaml` 下全部 CLI。

## 安装过滤

所有 scope 共用以下规则，rsync 与 cp 回退一致：

- 排除各层 `README`、`README.md`、`readme.md`；唯一例外是直接位于 `references/` 下的 `README.md`，包含共享契约与技能内的参考索引。例外不穿透 `tests`、`evals` 等目录排除规则。
- 排除研发资源与系统垃圾文件：`tests`、`evals`、`test-core.sh`、`grader.md`、`.DS_Store`，以及 `__pycache__`、`.pytest_cache`、`.hypothesis`、`*.pyc`、`*.pyo` 缓存。
- 保留运行脚本、共享库、`agents/openai.yaml` 和技能执行所需的 `validate-*` 等产物校验脚本；不按名称中的 `test` 或 `validate` 泛删。
- 默认不安装 `agent-publish` 与 `kb-publish`：`--scope=a`/`s`、整元库树、`agent/` 树、技能父目录来源都跳过它们，也不建立其 IDE 链接。规则由 `agent-install` 本地维护，不写进技能清单。

同步目录内旧的排除项会清理；顶层清理同一安装源上次管理且本次已从源端删除的项，以及源端仍提供但按过滤规则排除的类别根项（如桶级 `README.md`）。安装源清单存放在 `$HOME/.agents/.agent-install/manifests`，不进入 IDE 链接。无清单记录的本地或第三方顶层项保留；同名项被多个安装源管理时，只要仍有任一源声明即保留。未选 scope 和 IDE 自有文件不受此规则清理。所选分类内保留的第三方资源也会建立 IDE 链接，但不因建立链接而清理其内容。预览报告过滤、清理和链接范围，不写盘。

研发资源留在元库，相关维护说明中的测试、评测路径须在元库执行。

### 显式安装发布技能

只有显式选择才安装这两个发布技能，并解析其 manifest 完整依赖闭包（含 `platform/distribution/publishing` 及其运行依赖），同时建立精确锁、归属记录与 IDE 链接：

- 包名：`--packages agent-publish`、`--packages kb-publish`，或逗号分隔的同类列表。
- 单技能路径：`--packages /path/to/agent/skills/agent-publish`（`--from` 同样可用于路径）。

父目录或整树中包含这两个技能**不构成**显式选择。显式 `--meta` 优先决定清单与依赖来源；直接给单技能路径且未传 `--meta` 时，从路径向上推断唯一包含所需依赖的元库根，找不到或有多个候选时在任何写入前失败。已有环境中旧版安装的发布技能、IDE 链接与归属记录在默认安装下保持原样，不会被隐式卸载。

## `--workspace` 推断

未传 `--workspace` 时：

1. 自调用时 cwd 上溯找 `.docsconfig`。
2. 从 `AGENT_ROOT/AGENT_DIR/configs` 读取 `WORK_SPACE`。
3. 任一文件、字段缺失时，询问 `--workspace`；不猜路径。

显式 `--workspace` 绕过上述推断，因此工程级 target 不要求 `.docsconfig`。推断源只用于读取；本次仍写入 `$HOME/.agents/configs`。

若推断值与已有全局 `WORK_SPACE` 不同，dry-run 显示冲突，实跑在任何写入前退出。用户确认保留旧值或使用新值后，显式传入所选 `--workspace` 再执行。全局值缺失或与推断值相同则正常执行；已显式给值时无需再次确认同一参数。

## 安装副本调用

技能依赖同一 Agent 树的 [共享库](../../../modules/core/foundation/scripts/lib/docs-core.sh)；不能只复制技能目录到空环境后执行安装器。已有完整安装树时：

```bash
bash "$HOME/.agents/skills/agent-install/scripts/agent-install.sh" \
  --meta /path/to/ai-knowledge --scope=a --target /path/to/project \
  --agents=codex --workspace "$HOME/workspaces" --dry-run
```

外部源（安装副本可不传 `--meta`）：

```bash
# 单技能（含 SKILL.md 的 cli: 依赖）
bash "$HOME/.agents/skills/agent-install/scripts/agent-install.sh" \
  --scope=s --from /path/to/zto-docs/agent/skills/ops-diagnose \
  --agents=cursor,codex --workspace "$HOME/workspaces"

# 仅 CLI
bash "$HOME/.agents/skills/agent-install/scripts/agent-install.sh" \
  --scope=c --from /path/to/zto-docs/agent/cli/ops-diagnose \
  --agents=cursor,codex --workspace "$HOME/workspaces"

# 整树
bash "$HOME/.agents/skills/agent-install/scripts/agent-install.sh" \
  --scope=a --from /path/to/company-or-meta \
  --agents=cursor,codex --workspace "$HOME/workspaces"
```

## 平台适配

安装器在 Bash 5+ 上运行，按平台选择链接实现，行为对上层一致：

| 平台 | 目录链接 | 文件链接 | CLI venv | 说明 |
| --- | --- | --- | --- | --- |
| Linux / macOS | POSIX 符号链接 `ln -s` | POSIX 符号链接 | `bin/python` | 默认行为 |
| Windows（Git Bash / MSYS / Cygwin） | 目录 junction `mklink /J` | 硬链接 `mklink /H` | `Scripts/python.exe` | 无需管理员权限或开发者模式 |

- 平台由 `OSTYPE` / `uname -s` 判定；`to_native_path` 用 `cygpath -w` 做路径转换。
- `platform_link_create`（`lib/path.sh`）统一创建入口，`symlink_points_to` 同时识别符号链接、junction 与硬链接（后者用 inode 同一性 `-ef` 判定）。
- rsync 缺失时 `sync_dir` 自动回退到 `cp -R` + 排除项清理；功能一致，增量效率较低。
- 测试可注入 `LINK_CREATOR`、`WINDOWS_PATH_CONVERTER`、`AGENT_INSTALL_PYTHON`、`AGENT_INSTALL_VENV_PY_REL` 模拟 Windows 行为，无需真实 Windows 环境。
- Windows 下 IDE 目录默认位于 `$HOME`（如 `C:\Users\<用户>\.workbuddy`）；若目标已存在且非链接，仍按覆盖边界先备份。
