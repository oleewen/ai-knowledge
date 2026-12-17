# docs-build Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。

## 判定

1. 读 `category`：`should-trigger` / `should-not-trigger`
2. **硬门**：以本 eval 的 `assertions`（按 `priority`）为准；`evidence` 逐条对应 `assertions[].id`
3. **协议释义**（仅当 assertions / prompt 覆盖时强制）：写前意图澄清 → 单单元提取/README/导航 → 预检后归并 → 烤干含受众维 A/B/C/E；INDEX 只更实体导航块（`### 3.2` 或标记块），不包揽 docs-indexing / overview / OKF。见 [gates.md](../references/gates.md)、[modules/core/collaboration/contracts/unit-cycle.md](../../../modules/core/collaboration/contracts/unit-cycle.md)
4. 任一适用断言失败则整例 fail；无失败但存在未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass

## 证据要求

`evidence` 为字符串数组，每条写明断言 id、`pass` / `fail` / `not_run` 及依据。

- 响应行为：引用实际响应短句与位置
- 执行行为：实际工具调用、退出状态及关键输出；只说「将运行」不证明已执行
- 产物行为：实际文件路径与相关内容/差异
- 缺证据标 `not_run`；不编造日志或文件

脚本回归：`python3 -B -m unittest discover -s tests -v`（技能目录内）。完整行为评测不能由字符串匹配代替。
