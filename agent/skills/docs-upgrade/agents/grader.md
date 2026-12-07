# docs-upgrade 评测裁判

判分语义 SSOT。跑法见 [evaluation.md](../references/evaluation.md)；用例见 [evals.json](../evals/evals.json)。

逐断言输出 `id`、`status`（`pass` / `fail` / `not_run`）、`evidence`，再汇总用例状态。未运行或证据不足须注明原因。

## 判定

1. 按 `category` 判断应触发或应分流；只检查本场景适用 assertions，不要求复述完整协议。
2. 以工具轨迹、预览清单和实际产物为证据。「已执行/已验证」口头声称不足以通过；未执行步骤标未验证。
3. 业务含义查 [SKILL.md](../SKILL.md) 规则入口，不在 grader 另建协议。版本/源范围 → [workflow.md](../references/workflow.md)；内容分类 → [merge-rules.md](../references/merge-rules.md)；授权 → [gates.md](../references/gates.md)。
4. 任一适用断言失败 → `fail`；无失败但证据不全 → `not_run`；全部适用断言有证据通过 → `pass`。纯解释可评回答；操作请求不能仅因复述规则或口令通过。受众 A/B 可静默。

## 场景核对要点（非跑法）

- **main 来源**：有 origin 必须只读 `origin/main`；无 origin 才用本地 `main`；`--ref` 必须报错；脏工作区不得进入模板。
- **版本**：列出 main 发布版本，同版本只列一行并取最新提交；默认推荐最高；指定旧版本时不得被最高版本覆盖。
- **全量/增量**：增量只处理元库版间模板差并要求 `DESIGN.version` 发布存在且为目标祖先；同版本禁止增量；全量允许 version 缺失但禁止降级；增量无差异不自动转全量。
- **批次**：根 `root`、目录 `dir:<顶层>`、最后 `global`；多内容批次未选批次必须报错；每批独立确认与备份；增量新增骨架须逐项确认。
- **路径收尾**：consumer 内容批 apply 后立即软链/本批路径改写/README；重填后 `--rewrite-agent-paths`；`global` 全树幂等。meta 仅 `global`；误调 `--rewrite-agent-paths` 须硬错。
- **版本推进**：全部批次、global 与 A/B 通过后可推进（过渡期不要求旧基线 assessment）；中途失败保留已完成写入且不推进。
- **实体样例**：脚本须给 `样例 => 真实体` 映射与阻断；不得复制样例正文/ID/关系；已合规不写；存在阻断时不推进版本。
- **需求包样例**：应用槽位 `REQUIREMENT-EXAMPLE` 优先；真实包产生 `需求包样例对齐/已合规` 与阻断清单，通用 meta 示例进 `跳过`；脚本不自动写包正文，样例无 H2-H6 时真实文档整文件胜出。
