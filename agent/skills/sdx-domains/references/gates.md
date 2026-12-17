# sdx-domains 推进协议（binding）

绑定 [写前意图澄清](../../../modules/core/collaboration/contracts/clarify.md)、[单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) 与 [写后烤干](../../../modules/core/collaboration/contracts/grilling.md)。共享状态机、`C/M/G/F`（无 `S`）及重开规则只在共享文件维护。误用见 [anti-patterns.md](anti-patterns.md)。

## 当前段

一个总图映射块，或一份 `DOMAIN-{BD-ID}.md` 中的单个章节。路径与写后默认表见 [workflow.md](workflow.md)。

公共六项之外，明确：文档根、总图/分域、已有 BD-ID、当前段涉及的实体与证据、已有文件或新文件。没有 `IDEA-ID`、七章或里程碑参数。

请求或前文已明确当前段的目标、范围、路径，并给出写前 `C` 或等价写入授权时，沿用该授权，不重新索取同一确认。新发现的事实缺口或语义选择仍按下文停问。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 非 `company` / 缺配置 / 文档根不明 | 报告实际值并停写；不改配置绕过 |
| 层级、实体身份或当前段关系证据不足 | 停该段；列缺口；材料中的 ID ≠ 已核实实体 |
| 改变 BD↔VC、BSD-L1/CAP 归属、范围/非范围、PL 映射 | 给结论、推荐与数字选项，待确认 |
| 与已确认总图、其他域、knowledge 或前文冲突 | 同上；前文回改后按共享协议重开受影响段 |
| 借重构正文静默迁移文件名/id/路径 | 禁止；先核对既有引用 |

## 写入边界

只写已确认的 `{DOC_DIR}/domains/` 对象；不创建 knowledge 实体，不改其关系，不代写下层方案或需求。用户明确要求重写已确认内容时，将该内容列为重开对象；不能把它混入 `F` 的剩余补齐。

技术选型超出本技能产物边界。只引用已确认决策中的相关约束；需要新 ADR 或修改 knowledge 时，先明确额外任务范围，不自动创建。
