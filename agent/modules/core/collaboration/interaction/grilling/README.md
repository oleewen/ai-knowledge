# grilling · 决策挑战与收敛（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：写后/决策挑战与收敛：暴露假设、冲突、反例并收敛到可执行结论；依赖 `interaction/questioning`。现行协议见 [contracts/grilling.md](../../contracts/grilling.md)。
> **边界**：本包不定义写前门禁、动作字母或写入权限；领域提供检查条件，Skill 绑定动作与风险；未闭合事项交 `session/todo`。

## 文件级目标目录树

```text
agent/modules/core/collaboration/interaction/grilling/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 挑战维度、fallback、收敛与停点
├── profiles/        # 可选领域挑战 Profile
├── src/             # 问题分类、去重与收敛判定
└── tests/           # 挑战/反例/裁决与未闭合事项
```

## 公开输入输出与依赖

- 输入：已生成产物、待裁决冲突、领域条件；通过 `questioning` 组织追问。
- 输出：挑战问题、反例、裁决结果、未闭合待办（交 `session/todo`）与是否需要重开的信号；不直接写文件。
- 依赖：`interaction/questioning`（必选）；不依赖 `authorization`（写权限归该包）或领域实现。

## 独立升级验收

- 能识别假设、冲突与反例；裁决记录可追溯；未闭合事项显式移交待办，不静默放行。
- 可点击链接仅指向现存 `contracts/grilling.md`。
