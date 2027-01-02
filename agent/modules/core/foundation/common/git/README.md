# git · 仓库操作（目标态）

> **定位**：Foundation `common/` 通用基础独立发布包：Git 仓库探测、提交/分支/状态/远端/身份等基础操作封装。
> **边界**：依赖 Runtime（调用外部 git 进程）；为 Federation/Indexing/Distribution 提供只读或受控操作；审批/授权归 Engineering/Collaboration。完整依赖矩阵见 [foundation/README.md](../../README.md)。

## 当前入口

[清单](manifest.yaml) 导出 [Python 接口](__init__.py)。`inspect(repository)` 返回仓库根、分支、提交、首选远端和原始 NUL 分隔状态。禁用可选锁和交互。`remote.sh` 保留无 Git 命令时的本地配置读取。

## 按需只读查询

下列函数的首参均为本地仓库路径 `repository`。新查询清除继承的 Git 环境变量，禁止传输协议、交互、可选锁与替换对象。结果只代表查询当时的现场，调用方在推进前须复核。

| 接口（省略首参） | 结果 |
| --- | --- |
| `valid_branch_name(name)` | 校验字面短分支名，返回布尔值，不检查存在性 |
| `current_branch()` | 短分支名，分离头返回 `None` |
| `resolve_commit(revision="HEAD")` | 单次解析提交 ID，空仓或无法解析返回 `None` |
| `is_ancestor(ancestor, descendant)` | 祖先关系，非祖先返回 `False`，无效提交抛出异常 |
| `common_dir()` | 多工作树共享的 Git 目录绝对路径 |
| `worktrees()` | 原始 porcelain 字节，字段以 NUL 分隔，记录以双 NUL 结束 |
| `status(*, paths=(), untracked=True, ignored=False, renames=True)` | porcelain v1 原始 NUL 字节，默认逐文件列出未跟踪项。包含忽略项时须启用未跟踪项 |
| `index(*, paths=(), stage=False)` | 索引路径的 NUL 字节，启用 stage 时附模式、对象 ID 和阶段 |
| `diff(*, paths=(), cached=False, base=None, target=None, renames=None)` | 含二进制补丁的原始字节。重命名检测默认沿用 Git 配置，传入 `True` 强制开启，`False` 强制关闭。默认比较索引与工作区，cached 比较提交与索引。可指定起点，比较两个版本时同时传 base 和 target 并关闭 cached |

`paths` 为相对查询目录的字面路径序列，空序列不限制范围。无匹配返回空字节。除表中约定的否定结果外，Git 失败抛出 `subprocess.CalledProcessError`，超时抛出 `subprocess.TimeoutExpired`。

## 单步写操作

首参为仓库路径 `repository`。所有操作都要求关键字参数 `branch`（当前短分支名）和 `expected`（完整 HEAD 提交 ID）。目标和来源使用本地短分支名，版本使用完整提交 ID。

| 接口（省略公共参数） | 行为 |
| --- | --- |
| `create_branch(target)` | 从预期 HEAD 创建新分支，当前分支不变 |
| `switch_branch(target, target_head=...)` | 切换到指定版本的已有分支 |
| `add_worktree(path, target, target_head=...)` | 在未占用的绝对路径检出已有分支 |
| `remove_worktree(path, target, target_head=...)` | 移除同仓另一棵已登记的干净关联工作树，要求规范绝对路径，保留分支 |
| `merge_isolated(source, source_head=...)` | 仅在关联工作树根目录执行非快进合并 |
| `fast_forward(source, source_head=...)` | 仅允许当前提交沿祖先关系快进 |

成功返回 `Change(before, after)`，身份为（分支名，提交 ID）。新增工作树时从调用树到新增树，移除时从被移除树到调用树，其余均观察调用树。

脏树（含忽略项）或预期不符抛出 `ValueError`。Git 写命令失败或超时保留原异常，附调用树的 `after`、`status` 和 `worktrees`，复查失败的字段为 `None`。写后复查失败时操作可能已经生效。冲突留在原处，不重置、不强删、不重试。多次检查和写入不具备事务原子性，调用方负责审批、互斥与恢复。

## 文件级目标目录树

```text
agent/modules/core/foundation/common/git/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 操作语义、只读与失败契约（Markdown）
├── src/             # 实现（优先 Python；调用 git 进程）
├── resources/       # 公开资源定位声明（按需）
└── tests/           # 仓库探测、状态、远端与失败夹具
```

## 职责与依赖

- 职责：Git 仓库探测、提交/分支/状态/远端/身份等基础操作封装。
- 依赖与边界：仅操作基础；不定义审批规则与发布 Tag 策略；依赖 Runtime；不反向依赖 Agent 基础或 Federation。
- 独立升级：本包有独立 `manifest.yaml`/`version`；变更按公开契约兼容判定。

## 公开输入输出与失败处理

- 输入：仓库路径、只读/受控操作参数与环境上下文。
- 输出：状态/分支/远端/操作结果与明确诊断；失败返回非零，不静默变更仓库。
- 验收条件：错误可诊断、只读优先、不静默变更仓库、跨平台路径处理；未运行检查不得计为通过。

## 独立升级验收

- [ ] 身份/版本唯一，声明直接依赖 Runtime 且无环。
- [ ] 源码树与安装树均可定位公开资源；最小隔离安装可运行。
- [ ] 包级回归通过；失败恢复与恢复后复验有证据。
