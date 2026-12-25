# 业务对象与共享引用

在[四层联邦](federation.md)中，交易方案维护 BO-ORDER，售后方案只扩展退货原因与复核状态。v2 的 BO 在 ontology 下声明一个 main_definition_bs。企业库维护对应 BS。以下字段可加入订单的 Profile。

```yaml
main_definition_bs: BS-TRADE
shared_bo: true
identity_fields: order_no
attributes: '[{"id":"total","meaning":"总金额"}]'
states: '[{"id":"paid","meaning":"已付款"},{"id":"closed","meaning":"已关闭"}]'
transitions: '[{"id":"close","from":"paid","to":"closed"}]'
completion_rules: 订单已关闭
local_extensions: '[{"bs":"BS-RETURN","attributes":[{"id":"reason","meaning":"退货原因"}],"states":[{"id":"review","meaning":"复核中"}]}]'
```

属性、状态和转换用宿主内唯一的 id 定位，重排保留 id。转换两端必须指向公共状态。每个扩展 BS 仅登记一组增量，局部属性与状态不得占用同类公共标识，也不能重写身份、转换或完成条件。人工凭据可只登记主定义和属性，无需 DD、ENT 或表。

履约单 BO-SHIP 和售后单 BO-RETURN 各自建档。履约单用 identity_fields 指明 shipment_no，设置 independent_lifecycle 为 true，维护自己的状态、转换和完成条件。两份文档均在关系段单侧声明 `- maps_to: BO-ORDER`。交易库无需复制消费方的正文或维护反向边。跨库引用在消费库的 dependency 中登记目标库和 BO-ORDER。

```python
from modules.knowledge.federation.business_objects import query_object

order = query_object(trade_docs, "BO-ORDER", consumers=[returns_docs])
shipment = query_object(shipping_docs, "BO-SHIP")
```

路径指向各库 docs。dictionary 从公共属性的 id 和 meaning 派生，extensions 按 BS 保留局部增量。references 返回关联对象，consumers 仅反查本次读取范围内的声明。缺少主定义库或无法核实 BS 时查看 UNVERIFIED 和 gaps。
