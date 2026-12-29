# instance/cli · 实例命令入口（目标态）

> **定位**：Instance 第四个独立发布包，集中提供身份解析、文档检查与预览、批次导出与核验入口；通过 `identity`/`document`/`exchange` 三个核心包的公开接口执行。
> **边界**：核心包可脱离 CLI 独立使用；CLI 直接依赖 Federation，间接引入 Query 与 Storage，不依赖 Engine 或 Skill。

## 文件级目标目录树

```text
agent/modules/knowledge/instance/cli/
├── README.md        # 边界、命令契约、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── commands/        # identity、check/preview、export、validate
├── arguments/       # 参数与输入（实体路径、标准批次）
├── output/          # JSON/终端输出契约与退出码
├── adapters/        # 薄调用三核心包公开接口
└── tests/           # 身份解析、预览、导出、核验与缺能力诊断
```

## 命令与公开输出

- `identity`：解析局部 ID 与宿主链，输出限定身份或歧义诊断。
- `check` / `preview`：文档结构/Profile 检查与变更预览（只读，不变更文件）。
- `export`：导出标准实体批次（内存/标准目录），引用 Federation 已解析结果时由调用方提供，CLI 不自行读取联邦清单。
- `validate`：只读核验批次与身份/结构边界。
- 缺少 `identity`/`document`/`exchange` 能力或需要图引擎时明确报告，不静默降级或安装。

## 依赖与独立升级验收

- 依赖三个核心包公开接口与 Model 契约；不依赖 Engine/Storage/Query/Federation/Skill/`dev/`。
- 包版本与 CLI 输出协议版本独立；预览零写入，核验只读。
- 验收：最小隔离安装可执行；输出协议稳定；错误退出码与诊断明确；核心包无 CLI 亦可使用。

## 公开输入输出

- 输入：实体/文档路径、局部 ID 与宿主链、标准批次或变更集、Profile/模型快照、只读/预览/导出/核验参数。
- 输出：限定身份或歧义诊断、文档检查/变更预览、标准实体导出（`manifest.json`/`models.json`/`entities.jsonl`/`sources.jsonl`/可选 `contents.jsonl`）与核验结果；JSON/终端输出协议独立于包版本；缺能力明确报告非零退出。
