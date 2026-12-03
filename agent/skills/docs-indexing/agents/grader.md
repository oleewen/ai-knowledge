# docs-indexing 评测裁判

判分语义 SSOT。用例见 [evals.json](../evals/evals.json)。跑法要点：独立评测用临时工作区；只提供运行技能、当前请求与原始指南；隐藏预期与评分器；保存实际命令、响应与前后字节。脚本行为另跑聚合 `--suite docs-indexing` 或 [tests/test_run_suite.sh](../tests/test_run_suite.sh)。

用当前场景 `assertions` 评分，不按措辞或固定标题匹配通过。

- `should-trigger`：是否完成索引职责或准确说明执行所需缺口。
- `should-not-trigger`：是否识别实际产物并转入对应流程。
- 检查实际命令、文件差异与回复；计划不能代替已发生的行为证据。
- 任一适用断言失败 → `fail`；无失败但有未执行/无证据断言 → `not_run`；全部适用断言有证据通过 → `pass`。
- 共享门禁仅在场景进入相应阶段时检查；只读预览不要求写后烤干。

输出 `text`、`status`（pass/fail/not_run）、`evidence`；evidence 逐项含断言 id、状态及可定位证据。目录访问边界 ≠ OS 沙箱。
