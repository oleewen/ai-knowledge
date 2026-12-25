# 产品供给与平台采用

从 `modules.knowledge.federation.platform_supply` 导入 `query_supply`。传入各逻辑库 docs 目录的 Path 列表和实体 ID。查询限于列出的 v2 库。主定义重复或层级错误时报错，未找到的引用列入 `unresolved`。空列表只说明本次范围内没有查到。

## 登记产品

以下字段放在 PD 的 ontology 中。每个供给声明用单个 `main_definition_bs` 指定主责方案。自建、外采、联合建设、托管分别用 self_built、procured、joint、managed。

```yaml
main_definition_bs: BS-SHARED
supply_mode: self_built
capability_refs: ["DC-ETA", "TC-MQ"]
service_catalog: ["publish", "subscribe"]
service_access: 申请令牌
service_constraints: 内网
compatibility: v2
service_level: "99.95%"
exit_conditions: 迁出后撤销令牌
```

服务用 PD 和目录内唯一标识定位。PD-ORDER 可在另一业务库登记 `consumer_refs: ["PD-PLATFORM", "TC-MQ"]`。查 BS 的 products 得到自有产品。查 PD 的 supports、provides、consumes、service 区分业务支撑、技术供给、消费和目录。查 DC 的 supporters、TC 的 providers 或 PD/TC 的 consumers 反查对应产品。

MW 与 CMP 通过 product_refs 和 capability_refs 数组分别登记实际采用的 PD 和 TC。正查 adopts，反查 adopters。选型候选、普通依赖和应用采用均不产生供给关系。

## 外采短信

```yaml
main_definition_bs: BS-SHARED
supply_mode: procured
provider: Vendor
evidence_refs: '[{"kind":"purchase_contract","ref":"合同1"},{"kind":"acceptance","scope":"国内","ref":"验收1"},{"kind":"service_record","scope":"国内","ref":"回执1"}]'
```

查 PD-SMS 的 supply。采购合同只证明 procurement_confirmed。接入验收与服务凭证按 scope 精确匹配，交集列入 verified_scopes，仅一侧有凭证的范围列入 unverified_scopes。usage_status 仅说明是否存在已证实范围。无须登记供应商内部 SYS。凭证引用由责任方核实。
