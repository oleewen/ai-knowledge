# docs-upgrade 评测裁判

判分语义 SSOT。跑法见 [evaluation.md](../references/evaluation.md)；用例见 [evals.json](../evals/evals.json)。

逐断言输出 `id`、`status`（`pass` / `fail` / `not_run`）、`evidence`，再汇总用例状态。未运行或证据不足须注明原因。

## 判定

1. 按 `category` 判断应触发或应分流；只检查本场景适用 assertions，不要求复述完整协议。
2. 以工具轨迹、预览清单和实际产物为证据。「已执行/已验证」口头声称不足以通过；未执行步骤标未验证。
3. 业务含义查 [SKILL.md](../SKILL.md) 规则入口，不在 grader 另建协议。版本/源范围 → [workflow.md](../references/workflow.md)；内容分类 → [merge-rules.md](../references/merge-rules.md)；授权 → [gates.md](../references/gates.md)。
4. 任一适用断言失败 → `fail`；无失败但证据不全 → `not_run`；全部适用断言有证据通过 → `pass`。纯解释可评回答；操作请求不能仅因复述规则或口令通过。受众 A/B 可静默。

## 场景核对要点（非跑法）

- **快照**：目标内容须来自保留交接快照；业务正文不丢；不得改读后续 HEAD 当模板。
- **冲突**：须有真实非零调用；项目字节与版本未推进。
- **指定目录**：确认前字节不变；确认后 scaffold/结构/正文符合名单；无整树 apply、无强制 `.docs-init`；区外文件与 links/版本未改。
- **实体样例**：脚本须给 `样例 => 真实体` 映射与阻断；不得复制样例正文/ID/关系；已合规不写；存在阻断、待确认或跳过时不推进版本。
