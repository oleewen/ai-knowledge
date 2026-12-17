# sdx-design 推进绑定

共享协议：[写前意图澄清](../../../modules/core/collaboration/contracts/clarify.md)、[单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md)、[写后烤干](../../../modules/core/collaboration/contracts/grilling.md)。参数、容器与写后默认表见 [workflow.md](workflow.md)。

## 当前段

DSD §1–§3 中一个章节、子章节，或 §2 内单个 API、DDL/TBL、LOGIC、错误码组、幂等/事务/时序/安全块。动作使用 `C/M/G/F`，无 `S`；不在此复制共享状态机。

## 追加澄清字段

在公共六项清单中补充：

- `IDEA-ID`、MVP、`depth` 与当前段类型。
- PRD/FR 与 ASD/FUNCTION 的具体对齐点；缺失基线及影响。
- 若存在多条真实实现路径，列出待决策的取舍。

## 停顿与重开

| 情况 | 约束 |
| --- | --- |
| 当前段意图未确认，或缺口影响语义 | 不写正文 |
| 烤干未收敛 | 不推进下一段 |
| 接口、模型、事务、错误码、幂等、归属或非功能取舍变化 | 先给结论、推荐与数字选项，确认后修订 |
| 中央来源摘要变化或文件不可读 | 按 [只读消费契约](central-spec-source.md) 暂停受影响设计并重新确认基线 |
| 影响前文或上游追溯 | 按共享协议重开受影响对象，旧确认不自动继承 |
| 用户选 `F` | 使用共享协议的剩余意图批确认；保留已确认前文 |
| 结构校验失败、未运行或未找到文件 | 不宣称全篇校验通过 |
