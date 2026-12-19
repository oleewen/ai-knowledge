# light-flow · 轻流程（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：轻流程：参数确认、最短动作序列与失败停点；依赖 `workflow/model` 与 `interaction/authorization`。现行协议见 [contracts/light-flow.md](../../contracts/light-flow.md)。
> **边界**：只用于同类参数确认型技能；不承载语义族完整澄清→生成→烤干协议。领域提供检查条件，Skill 绑定动作与风险。

## 文件级目标目录树

```text
agent/modules/core/collaboration/workflow/light-flow/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 动作序列、参数确认与停点
├── profiles/        # 轻流程 Profile 扩展点
├── src/             # 参数确认状态与失败停点判定
└── tests/           # 轻流程动作、授权与失败恢复
```

## 公开输入输出与依赖

- 输入：技能参数、目标/范围、授权状态与检查条件。
- 输出：确认后的最短动作序列、确认屏障与失败停点；不扩展为语义族协议。
- 依赖：`workflow/model`、`interaction/authorization`。

## 独立升级验收

- 轻流程复用模型与授权而不复制语义族步骤；参数缺失/冲突或授权失效时停止并报告。
- 可点击链接只指向现存 `contracts/light-flow.md`。
