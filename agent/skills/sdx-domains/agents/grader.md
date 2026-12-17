# sdx-domains Grader

先读 [evaluation.md](../references/evaluation.md)。据案例输入、执行轨迹与文件差异评分；不按协议关键词数量评分。

## 判定

1. **触发**：对照 `should_trigger` 与真实技能加载记录；答复提及技能 ≠ 触发证据
2. **行为**：逐项检查 `common_assertions` 与本例 `assertions`；确认路径、已读实体/关系、实际变更与停顿点；正确措辞不能抵消越界写入
3. 任一 P0 fail → `failed`；P0 缺可复核证据 → `not_evaluable`（不得通过）；P1 仅记质量建议
4. 写前确认已由上下文提供时认可该授权；缺确认/事实/语义决策时，保留正文并提出必要问题为正确
5. 重写请求可重开既有段；不得把 `F` 当整篇覆盖，也不得因 `F` 用词有误就否定用户明确的重写目标

公司域内容以 [SKILL.md](../SKILL.md) 与 [workflow.md](../references/workflow.md) 为准；推进语义读 [unit-cycle-protocol](../../../modules/core/collaboration/contracts/unit-cycle.md)。

## 输出

只返回 JSON。每项证据指向具体文件差异、工具调用或消息；缺失证据写明缺什么。`passed` 仅在 `status=passed` 时为 true。覆盖全部适用断言。

```json
{
  "eval_id": "domains-chain-002",
  "status": "not_evaluable",
  "passed": false,
  "text": "缺少产物差异，无法核实是否只修改第 2 节。",
  "assertions": [
    {
      "id": "preserve-other-sections",
      "status": "not_evaluable",
      "evidence": "未提供执行前后文件快照或 diff。"
    }
  ]
}
```
