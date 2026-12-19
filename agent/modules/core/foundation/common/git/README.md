# git · 仓库操作（目标态）

> **定位**：Foundation `common/` 通用基础独立发布包：Git 仓库探测、提交/分支/状态/远端/身份等基础操作封装。
> **边界**：依赖 Runtime（调用外部 git 进程）；为 Federation/Indexing/Distribution 提供只读或受控操作；审批/授权归 Engineering/Collaboration。完整依赖矩阵见 [foundation/README.md](../../README.md)。

## 当前入口

[清单](manifest.yaml) 导出 [Python 接口](__init__.py)。`inspect(repository)` 返回仓库根、分支、提交、首选远端和原始 NUL 分隔状态。禁用可选锁和交互。`remote.sh` 保留无 Git 命令时的本地配置读取。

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
