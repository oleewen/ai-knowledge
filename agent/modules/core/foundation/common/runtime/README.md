# runtime · 环境与进程（目标态）

> **定位**：Foundation `common/` 通用基础独立发布包：环境探测、跨平台运行时选择（Bash 5+、Python 3.10+ 等）与进程调用适配。
> **边界**：被 Git 与上层复用；只读探测，不改全局环境；不依赖 Agent 基础或 Federation。完整依赖矩阵见 [foundation/README.md](../../README.md)。

## 当前入口

[清单](manifest.yaml) 导出 [Python 接口](__init__.py)。`select` 按最低版本选择 Bash 5 或 Python 3.10，`run` 使用参数数组，关闭标准输入并捕获输出和退出码。`bash.sh` 提供已有 Bash 启动探针。

## 文件级目标目录树

```text
agent/modules/core/foundation/common/runtime/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 环境探测、解释器/进程选择契约
├── src/             # 实现（跨平台探测与进程适配）
└── tests/           # 候选选择、缺依赖诊断、只读探测与 Windows/Unix
```

## 职责与依赖

- 职责：环境变量/路径探测、跨平台进程命令解析与运行时选择（Bash5/Python3.10+，优先项目 `.venv`）。
- 依赖：无运行依赖；被 `common/git` 依赖；只读探测、不修改全局环境。
- 独立升级：独立清单/版本。

## 公开输入输出与失败处理

- 输入：候选命令/解释器、所需最低版本、环境上下文。
- 输出：可执行路径/探测结果；无满足条件时返回明确诊断与非零。
- 验收条件：探针只读；Bash/Python 选择一致；Windows/Unix 兼容；失败可诊断。

## 独立升级验收

- [ ] 身份/版本唯一、最小隔离安装通过。
- [ ] 候选选择/缺依赖/跨平台回归通过。
