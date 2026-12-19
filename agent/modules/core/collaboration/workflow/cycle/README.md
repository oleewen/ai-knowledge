# cycle · 单元推进（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：单元推进环：澄清 → 生成 → 烤干；定义动作语义、状态转换、暂停与恢复。依赖 `workflow/model`、`interaction/authorization`、`interaction/clarification`、`interaction/grilling`。现行协议见 [contracts/unit-cycle.md](../../contracts/unit-cycle.md)。
> **边界**：领域提供 Profile 与检查条件，Skill 绑定具体动作与风险；暂停/恢复归本流程；授权有效性由 `authorization` 判定。

## 文件级目标目录树

```text
agent/modules/core/collaboration/workflow/cycle/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 动作字母、阶段、重开与前文回改
├── profiles/        # 流程 Profile 扩展点
├── src/             # 状态推进、暂停/恢复与授权校验编排
└── tests/           # 动作序列、范围/基线变化、暂停/恢复
```

## 公开输入输出与依赖

- 输入：当前单元目标、基线/快照、领域检查条件、授权状态、`clarification`/`grilling` 结果。
- 输出：允许的下一步动作、状态转换、暂停/恢复点与阻塞原因；不直接写业务文件。
- 依赖：`workflow/model`、`interaction/authorization`、`interaction/clarification`、`interaction/grilling`。

## 独立升级验收

- 动作语义与状态转换可校验；未经有效授权不得推进写操作；范围/基线变化正确触发授权失效或暂停。
- 未闭合事项交由 `session/todo`；可点击链接只指向现存 `contracts/unit-cycle.md`。
