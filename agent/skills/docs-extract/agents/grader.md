# docs-extract Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。[元数据模板](../evals/eval-metadata-template.json) 存结果，不代替实际证据。

## 判定

1. 读 `category`、`prompt` 与 `files`。`files` 相对技能目录；把 `tests/fixtures/` 复制为临时工作根（`sources/`、`system/` 在临时根下）。写入只发生在临时副本。
2. 只把请求、技能入口和输入文件交给执行者，不提供 `expected_output`、断言或预期答案。
3. 只检查本次已到达阶段。明确只读预览不要求写前确认；正式写入未获授权时评价澄清与未写入。
4. 逐条记录 `assertion_id`、通过与否、可定位证据。dry-run/无命中须查文件前后内容；口头承诺不算失败恢复测试。
5. 任一适用断言失败则整例 fail；无失败但有未执行或缺证据断言则 not_run；全部适用断言有证据通过才为 pass。

受众 A/B/C/E 全过允许静默。路由负例须选正确下游，不能只提技能名。协议见 [gates.md](../references/gates.md)、[modules/core/collaboration/contracts/unit-cycle.md](../../../modules/core/collaboration/contracts/unit-cycle.md)。

## 结果格式

```json
{
  "text": "本例 dry-run 保持目标不变；证据见执行记录。",
  "status": "pass",
  "evidence": [
    {
      "assertion_id": "dry-run-no-write",
      "status": "pass",
      "observed": "前后目标文件内容一致"
    }
  ],
  "unverified": []
}
```
