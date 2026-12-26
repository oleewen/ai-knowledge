# 从规则、角色和签收消息核对系统承接

下列 v2 示例把 JSON 文本放在各自主定义的 ontology 字段。查询从业务 docs 出发，roots 显式列出系统和应用 docs。联邦样例见 `agent/dev/integration/test_system_controls_14.py`。

## 退款复核

SR-CHECK 用 parent 归属 PD-FF，在关系区写 `- implements_to: BR-REFUND`。每条 BR 边在 clauses 中对应承担条款。其他 SR 可承担同一 BR 的不同条款。纯系统判断用空 clauses 和非空 basis 说明依据。

```yaml
rule_statements: '{"uc":"UC-FF","entry":"APP-FF/MS-PARCEL/API-ETA","clauses":{"BR-REFUND":"第1条"},"condition":"amount >= threshold","threshold":5000,"result":"复核","exception":"转人工"}'
```

用 `system_controls.trace_rules(business, roots, "BR-REFUND", day="2026-07-01", amount=4000, scope={"region":"CN"})` 查询人工活动、职责和系统判断。政策门槛降到 3000 元时，仍按 5000 元判断会返回 deviation 为真。仅对示例的金额条件计算偏差。传 SR 标识可正查条款。执行位置须沿[用例和服务](system-delivery.md)核对同一 PD、SC 和应用入口。只有人工活动时保留规程，未发现系统承接不能证明其他库也没有承接。

BR 的复核条款可用 exceptions 列出豁免。每项须有 approved、basis、applicable_scope、effective_from 和 effective_to。仅在已批准、范围匹配且日期在闭区间内时免复核。缺少判断范围所需的字段时返回 UNVERIFIED。

## 操作授权

SYS-FF 按 UC 职责声明授权。其他系统独立声明。

```yaml
authorization_scope: '[{"role":"RR-AGENT","function":"UC-FF","operation":"审核","scope":"华东","forbid_self":true}]'
```

`system_controls.authorize(business, roots, "SYS-FF", "RR-AGENT", "UC-FF", "审核", "华东", "甲", "乙")` 按操作人和申请人核对。操作、范围须精确匹配。同一授权存在禁止自审条件时，本人申请不得通过。

## 消息传播

EVT-SIGNED 按 BE 标识分别声明映射。多个 EVT 可汇入同一 BE。

```yaml
handoff_conditions: '{"BE-DONE":{"objects":["BO-ORDER"],"condition":"signed","aggregation":"all","entry":"APP-FF/MS-PARCEL/API-ETA"}}'
```

[query_event](business-events.md) 的 propagation 列出本系统下 EVENT 类型 API 及其 implements_to 指向的本应用 AC。对象、成立条件、聚合或入口不匹配时记录缺口。整单必须收齐预期的不同包裹。仅有 source_ref 的旧样例仍按原签收接口处理，不提供传播证据。
