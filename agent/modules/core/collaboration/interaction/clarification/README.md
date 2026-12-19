# clarification · 意图澄清（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：在生成前确认目标、范围、缺口、禁止臆测项与写入路径；依赖 `interaction/questioning`。现行协议见 [contracts/clarify.md](../../contracts/clarify.md)。
> **边界**：领域提供检查条件；Skill 负责交互、授权与具体动作；默认无缺口或经提问填平后，显式写前授权才可写入。

## 文件级目标目录树

```text
agent/modules/core/collaboration/interaction/clarification/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 澄清字段、六项清单、收口规则
├── profiles/        # 可选领域 Profile（默认在领域/Skill）
├── src/             # 缺口判定与收口校验
└── tests/           # 有/无缺口、冲突、授权前停点
```

## 公开输入输出与依赖

- 输入：用户意图、上下文、领域 Profile/检查条件；通过 `questioning` 提出缺口问题。
- 输出：目标、范围/非范围、已知缺口、禁止臆测项、写后烤干预期、写入路径；与基线绑定的待授权状态。
- 依赖：`interaction/questioning`（必选）；不依赖生成器、领域实现或运行时引擎。

## 独立升级验收

- 缺口被明确列出或被回答，未获写前 C（确认）不得进入写入；授权范围或基线变化后旧授权失效。
- 交互与规则用 Markdown/YAML/JSON Schema 表达；可点击链接只指向现存 `contracts/clarify.md`。
