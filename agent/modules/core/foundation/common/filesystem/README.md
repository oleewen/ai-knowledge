# filesystem · 文件与备份（目标态）

> **定位**：Foundation `common/` 通用基础独立发布包：路径、文件摘要、备份、原子替换与本机文件锁。
> **边界**：可脱离 Agent 工作区使用；为 Federation、Indexing、Document 提供公开文件操作；不解析联邦清单、不反向依赖 Agent 基础或 Federation。完整依赖矩阵见 [foundation/README.md](../../README.md)。

## 当前入口

[清单](manifest.yaml) 导出 [Python 接口](__init__.py)。`snapshot(root, relative)` 返回修改时间与摘要。`read_snapshot(root, relative)` 同时返回该基线和原始字节。`replace(root, relative, expected, content)` 锁定父目录并复核后替换。`backup` 仅创建新备份。目录锁要求 POSIX flock 和协作写入者，其他平台拒绝更新。`shell.sh` 提供路径、备份定位和底层复制，不负责批准覆盖。

### 识别文件外改

在 POSIX 上，`identity, content = read_identity(root, relative)` 返回同次读取的身份和原始字节。再次读取后比较完整的 `Identity(device, inode, mtime_ns, digest)`，即使修改时间和 SHA-256 相同，也能识别换了 inode 的文件。旧 `Snapshot` 仍只含修改时间和摘要，继续用于 `replace`。

调用方提供可信的根目录路径。根目录本身及相对路径各段拒绝符号链接，绝对的目标路径和含 `..` 的路径触发 `ValueError`。仅当同一父目录下两次查找均无目标时抛出 `FileNotFoundError`。父目录缺失、非普通文件、必需字段不全、读取中大小或变化时间异常、描述符与路径不一致均抛出 `Conflict`。读取不加锁，返回后文件仍可能变化。

### 排他发布与条件交换

`create_exclusive(root, relative, content)` 以 0600 创建，已有目标抛出 `FileExistsError`。`exchange(root, relative, expected, content)` 要求 `read_identity` 返回的 `Identity`，保留原件的普通权限位。两者写入同目录候选文件并执行 fsync，成功返回核实后的新身份。macOS 使用 renameatx_np，Linux 使用 renameat2，缺少原子操作时停止。

两者默认尝试锁定目标父目录，争用立即抛出 `BlockingIOError`。批量检查可先用 `with directory_lock(parent) as lock`，在上下文内传入 `lock=lock` 复用同一父目录锁。旧 `replace` 和 `transaction` 继续阻塞等待，勿在持有同一把锁时调用。

- 交换前身份不符抛出 `Conflict`，未发布。
- 换出件仍是原设备和 inode 但内容或时间变化时，复核两端再换回。确认成功抛出 `Restored`，其 `recovery` 指向保留的候选。先于父类 `Conflict` 捕获。
- 无法确认现场时抛出 `RecoveryRequired`，属于 `Unverified`。检查目标和 `recovery` 指示的位置，路径可能已缺失。不要自动重试或清理。

目录锁仅约束协作写入者。核验与下一次系统调用之间仍可能有外部写入。不同目录的加锁顺序和补偿由调用方负责。

## 文件级目标目录树

```text
agent/modules/core/foundation/common/filesystem/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 路径、摘要、备份、原子替换与锁契约
├── src/             # 实现（Python）
├── resources/       # 公开资源定位声明（按需）
└── tests/           # 路径越界、软链、原子替换、备份、并发锁
```

## 职责与依赖

- 职责：路径规范化与相对解析、文件读写与原子替换、原始字节摘要、备份、本机文件锁、软链/越界检查。
- 依赖：无（通用基础）；不反向依赖 Agent 基础或 Federation。
- 独立升级：本包有独立 `manifest.yaml`/`version`。

## 公开输入输出与失败处理

- 输入：路径、内容、锁/摘要/备份参数。
- 输出：规范化路径、文件内容或摘要（原始字节 SHA-256）、备份路径、锁句柄；失败返回明确诊断非零退，不静默覆盖。
- 验收条件：原子替换失败保留原文件；越界/危险软链拒绝；摘要按原始字节；并发锁互斥；备份可恢复。

### 基于文件快照的更新

1. 稳定读取目标文件，返回修改时间（mtime）和原始字节的 SHA-256 作为写前基线。读取期间发生变化时报告冲突，不交付混合快照。
2. 更新请求携带路径、写前基线和新内容。取得目标文件的本机锁后，在锁内重新读取快照。任一字段变化或文件消失时停止，报告基线冲突，保留外部修改。
3. 基线一致时在同一文件系统内原子替换。替换失败时保留原文件。持锁回读目标，核对实读摘要与预期内容摘要，一致才返回新修改时间和实读摘要。
4. 替换后若回读失败或摘要不符，明确报告已替换但未验证，停止后续写入，不自动重试或覆盖。所有路径均须释放已取得的锁。

## 独立升级验收

- [ ] 身份/版本唯一、无运行依赖、最小隔离安装可运行。
- [ ] 包级回归（往返、失败保留、越界拒绝、锁互斥）通过。
