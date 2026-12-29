# ontology/cli · 领域命令入口（目标态）

> **定位**：独立发布的本体领域 CLI，按能力组织命令（高频命令平铺，管理命令分组），编排 Engine 计算与 Storage 持久化；命令和 JSON 输出共用协议版本，与包版本分离。
> **边界**：实体输入仅接受标准批次；按命令检查可选依赖，可脱离 Skill 运行；核心模块与 CLI 均不得回调 Skill 私有实现。

## 文件级目标目录树

```text
agent/modules/knowledge/ontology/cli/
├── README.md        # 包边界、命令契约、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── commands/        # 平铺的高频命令 + 分组管理命令
├── arguments/       # 参数、标准批次输入与输出协议
├── optional/        # 按命令检查可选依赖（Storage/Engine/Query）
├── output/          # JSON/终端协议版本与诊断
├── adapters/        # 调用 Engine/Storage/Query 公开接口（薄编排）
└── tests/           # 命令、缺依赖、非法输入、只读校验与退出码
```

## 命令与协议边界

- 高频命令平铺（如 `validate`、`build`、`query`、`generate`、`entity`、`neighbors`、`path`、`stats`、`search`、`sparql`），管理命令分组。
- `validate` 全程只读，无需 Storage/Engine 写操作；`generate` 只写授权派生产物路径；`build` 只写授权 SQLite 路径；`query` 不依赖 Engine。
- 实体输入只接受标准实体批次（可来自内存或标准目录）；不得静默读取私有格式或绕过模型校验。
- CLI 输出与 JSON 契约使用独立协议版本；缺少可选依赖时明确报告退出码，不隐式安装。

## 依赖与独立升级验收

- 直接依赖 Model、Query 和 Instance CLI。生成、校验与构建启用 Engine，构建另启用 Storage，不依赖 Skill 或 `dev/`。
- 包版本、CLI 协议版本、模型/存储格式版本分别管理。
- 验收：独立安装可执行；`validate` 只读写保护；缺失能力明确报告；标准批次消费 Federation 已解析引用、来源与未解析项；不要求安装 Skill。
- 可点击链接只指向现存文件（如 `../README.md`、`../model/README.md`）。

## 公开输入输出

- 输入：标准实体批次（内存或标准目录：`manifest.json`/`models.json`/`entities.jsonl`/`sources.jsonl`/可选 `contents.jsonl`）、模型快照、命令参数与可选依赖状态。
- 输出：命令退出码与 JSON/终端协议结果（协议版本独立于包版本）、校验报告、生成的派生产物或 SQLite 路径、查询结果与覆盖/未解析/缺口说明；缺可选依赖明确报告，不隐式安装。
