# logging · 日志与输出流（目标态）

> **定位**：Foundation `common/` 通用基础独立发布包：日志级别与输出流、统一诊断格式与脱敏约定。
> **边界**：被各包/CLI 复用；不负责报告渲染（归 Validation Reporting）；不泄露路径/凭证/正文。完整依赖矩阵见 [foundation/README.md](../../README.md)。

## 当前入口

[清单](manifest.yaml) 导出 [Python 接口](__init__.py)。`emit(level, message, fields=..., stream=...)` 默认向标准错误写入 JSON 行，遮盖常见敏感字段。调用方仍须限制输入。`logging.sh` 供现有文本日志调用。

## 文件级目标目录树

```text
agent/modules/core/foundation/common/logging/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 诊断等级、输出流与脱敏契约
├── src/             # 实现（Python / Bash 薄入口）
└── tests/           # 级别、重定向、脱敏与失败输出
```

## 职责与依赖

- 职责：日志级别与输出流管理、结构化诊断、统一终端/文件输出入口与最小披露脱敏。
- 依赖/边界：通用基础，无运行依赖；不反向依赖 Agent 基础或 Federation。
- 独立升级：独立清单/版本。

## 公开输入输出与失败处理

- 输入：级别、消息、结构化字段、输出流目标。
- 输出：按约定格式输出至指定流；输出失败不静默吞错，返回可诊断结果。
- 验收条件：稳定格式、脱敏、可重定向、不静默吞错。

## 独立升级验收

- [ ] 独立身份/版本与最小隔离安装通过。
- [ ] 级别/脱敏/重定向/错误输出回归通过。
