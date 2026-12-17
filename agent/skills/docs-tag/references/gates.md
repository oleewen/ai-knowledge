# docs-tag 推进协议（binding）

本文件只定义本地绑定；步骤见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [轻流程动作](../../../modules/core/collaboration/contracts/light-flow.md) | `C/M/S/F`；**无 `G`**；不绑定语义族意图澄清或强制 grilling |
| [受众 A/B](../../../modules/core/writing/contracts/audience.md#轻流程-ab含-okf) | 写后 / 结果摘要出口 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一阶段而重复索取。

## 当前单元

单个 overview 文件；phase 是子阶段。当前文件未收敛不推进其他 overview。

## 执行前

- 收口 file、阶段及该阶段所需参数；展示解析路径与默认值。已明确值不重复问。
- `all` 或明确阶段序列授权正常衔接，**不**授权代选候选词，也不扩大到其他文件。
- `1-write` 必须有用户选择的 keywords 和/或 ignores（`--selected` / `--ignored`）；改种子、扫描范围、ignores 或 top-n 时先说明影响再确认。
- phase 3 前检查摘录表、视角标题与 ✅；空集若符合意图可占位，不明则停问。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 候选未选择、取消或零候选 | 保持目标不变；给调参或跳过选项 |
| 无法推断扫描根、目录不存在或扫描读取失败 | 报告具体路径；不回退别库、不把失败当空结果 |
| phase 2 无非空附录 | 提示先 `1-scan` + 选词 + `1-write` |
| phase 3 缺摘录表、缺视角或空集不符预期 | 报告缺口；由用户决定修正/接受空集/跳过 |
| 关键词明显越义、引用违规且无法确定修法 | 结论、建议与数字选项 |
| 未授权的下一阶段或下一 overview | 等待用户明确推进 |

每阶段后轻量校核；收敛后按共享协议等待。`M` 调参重跑；`S` 跳过当前单元或剩余阶段；`F` 只覆盖已确认剩余文件。完成前过受众 A/B。写后默认表见 [workflow.md](workflow.md#写后默认表)。
