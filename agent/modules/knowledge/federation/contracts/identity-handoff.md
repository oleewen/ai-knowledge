# 跨库业务身份交接

沿用[四层联邦的身份契约](federation.md)。在 v2 目标企业 BI 的 ontology 中，以 JSON 字符串声明来源 BI 和维度映射。交易 BI-ORDER 的 region 与履约 BI-FF 的 area 均表示配送区域。

```yaml
dimension_mapping: '{"BI-ORDER":{"region":"area"}}'
```

每个目标维度只接受一个映射来源，双方语义须一致。映射值按 handoff_context 校验。同名字段不自动传递。来源销售渠道 channel 留在 retained_context，不能据此填写物流渠道。

履约系统在本地宿主收紧 BI-FF 时可声明以下增量。lookup 指定业务对象与属性，derive 按输入字段精确查表。缺少命中项时不推测结果。

```yaml
identity_contract: BI-FF
dimensions: '[{"id":"warehouse","semantics":"仓库类型","required":true,"value_sources":["explicit","handoff_context","business_object_lookup","deterministic_rule"],"lookup":["BO-ORDER","storage"],"derive":{"field":"mode","cases":{"import":"bonded"}}}]'
```

从 modules.knowledge.federation.identity_handoff 调用公开查询。两个目录均指向各自的 docs，由查询分别读取治理父链。调用方提供已查得的对象数据，查询不连接订单服务。

```python
result = query_handoff(
    trade_docs, "BI-ORDER", fulfilment_docs, "BI-FF",
    values={"region": "CN"}, sources={"region": "explicit"},
    objects={"BO-ORDER": {"storage": "bonded"}},
)
```

也可分别提供 explicit、context 或 facts，例如 `facts={"mode":"import"}`。同一维度出现不同值或不同来源时报告冲突。目标校验通过后按目标契约与维度值判等。移除订单且无其他依据时返回 UNVERIFIED，missing 列出 warehouse，不使用默认策略，也不改变调用方义务。

用 `handoff_consumers(enterprise_docs, "BI-ORDER", "region")` 在指定企业库反查映射，示例返回 `{"BI-FF": "area"}`。

## 共享订单契约的交接

交易与履约分别沿自己的父链读取企业 BI-ORDER。即使契约标识相同，也要在企业声明 `dimension_mapping`，例如 `{"BI-ORDER":{"region":"region","customer":"customer"}}`。交易已知的客户类型随映射传入，未知时由履约方补齐。

下例两段增量分别放在隔离履约业务库的订单对象和履约系统库的系统实体上。企业允许客户类型取自入参、交接上下文或对象查询。应用直接继承系统要求。

```yaml
# 履约业务库
identity_contract: BI-ORDER
dimensions: '[{"id":"customer","required":true,"value_sources":["explicit","handoff_context","business_object_lookup"],"lookup":["BO-ORDER","customer_type"]}]'
---
# 履约系统库
identity_contract: BI-ORDER
dimensions: '[{"id":"warehouse","semantics":"仓库类型","required":true,"value_sources":["business_object_lookup"],"lookup":["BO-ORDER","storage"]}]'
combination_constraints: '[{"when_values":{"region":"跨境"},"requires_values":{"warehouse":"保税仓"}}]'
```

`when_values` 和 `requires_values` 均为非空映射，键为已声明维度，值为非空字符串。前者全部匹配时，逐项核对后者。缺值返回 `UNVERIFIED`，值冲突返回 `FAIL`。上例只演示一条路由约束，不能据此填入仓库类型。

```python
result = query_handoff(
    trade_docs, "BI-ORDER", fulfilment_app_docs, "BI-ORDER",
    values={"region": "跨境"}, sources={"region": "explicit"},
    objects={"BO-ORDER": {"customer_type": "零售", "storage": "保税仓"}},
)
```
