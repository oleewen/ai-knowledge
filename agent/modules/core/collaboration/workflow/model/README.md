# model · 流程公共结构（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：定义流程状态、动作、转换与 Profile 的公共结构；不引入运行引擎。
> **边界**：具体步骤、交互、授权与风险由 `cycle`/`light-flow`、领域和 Skill 绑定。

## 文件级目标目录树

```text
agent/modules/core/collaboration/workflow/model/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 状态/动作/转换语义与术语
├── schemas/         # 状态机、动作与 Profile 结构（JSON Schema）
├── profiles/        # 公共默认 Profile 与合并规则
├── src/             # 结构校验与 Profile 合并（无引擎）
└── tests/           # 状态引用、Profile 兼容与非法转换
```

## 公开输入输出与依赖

- 输入：状态定义、动作表、转换规则、Profile 分层配置。
- 输出：规范化状态/动作模型、合法转换与 Profile 合并结果；不执行工作流。
- 依赖：无运行依赖；`cycle` 与 `light-flow` 依赖本包公开契约。

## 独立升级验收

- 状态/动作/转换引用完整且无悬空；Profile 兼容判定明确；不引入运行引擎依赖。
