# docs-distill Grader

据 [evals.json](../evals/evals.json) 输出 JSON：`text`、`status`（pass/fail/not_run）、`evidence`。检查实际响应、命令与文件，不以计划或技能名代替行为证据。

## 判定

1. `should-trigger`：核对实际 DOC_DIR 与知识层、槽位边、契约依据、全量范围、第三列 delta 及执行模式
2. `should-not-trigger`：主路径分流正确且未执行额外 distill 写入
3. 明确只读请求不要求额外写前 C；契约缺失/冲突仍阻止语义预览。正式写入检查有效授权
4. 任一适用断言失败则整例 fail；无失败但有未执行或无证据断言则 not_run；全部适用断言有证据通过才为 pass

只读/无改动须核对前后字节；异常路径须观察实际非零退出。校验脚本成功不证明职责契约或正文蒸馏完成。协议见 [gates.md](../references/gates.md)。

独立评测只给技能、真实请求和隔离原始输入，隐藏预期答案。当前仅运行前置检查时，不要求伪造正文、烤干或归档产物。
