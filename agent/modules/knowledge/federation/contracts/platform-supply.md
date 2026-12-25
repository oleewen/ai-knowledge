# 产品供给与平台采用

从 `modules.knowledge.federation.platform_supply` 导入 `query_supply`。传入各逻辑库 docs 目录的 Path 列表和实体 ID。查询限于列出的 v2 库。主定义重复或层级错误时报错，未找到的引用列入 `unresolved`。空列表只说明本次范围内没有查到。

## 登记产品线

以下字段放在 PL 的 ontology 中。关系区用一条 `- parent: BS-SHARED` 指定主责方案。自建、外采、混合、联合建设和托管分别用 self_built、procured、mixed、joint 和 managed。混合供给的外采部分仍须核实供应商和采购证据。

```yaml
supply_mode: self_built
capability_refs: ["DC-ETA", "TC-MQ"]
service_catalog: ["publish", "subscribe"]
service_access: 申请令牌
service_constraints: 内网
compatibility: v2
service_level: "99.95%"
exit_conditions: 迁出后撤销令牌
```

服务用 PL 和目录内唯一标识定位。PL-ORDER 可在另一业务库登记 `consumer_refs: ["PL-PLATFORM", "TC-MQ"]`。查 BS 的 products 得到自有产品线。查 PL 的 supports、provides、consumes、service 区分业务支撑、技术供给、消费和目录。查 DC 的 supporters、TC 的 providers 或 PL/TC 的 consumers 反查对应产品线。

MW 与 CMP 通过 product_refs 和 capability_refs 数组分别登记实际采用的 PL 和 TC。正查 adopts，反查 adopters。选型候选、普通依赖和应用采用均不产生供给关系。

企业在 TC 维护准入、推荐、淘汰和例外，查 TC 的 `policy` 获取依据。TC 可先于 PL 建立。系统记录选型理由与 NFR。普通依赖无需建档。

MW、CMP 用 `implements_to` 单侧引用所属 APP，可直接指向 TC。CMP 可另指向零到多个 MW。服务条目用 `platform_service_refs: ["PL-PLATFORM#publish"]` 引用。查绑定的 app、middleware、services 和 runtime，目录外条目进入 unresolved。运行证据缺项时为 UNVERIFIED，凭据仅接受非空安全引用。采用声明本身不证明运行。

## 旧技术服务型 PD

核实供给职责后调用同模块的 `migrate_platform(old, "PL-MQ")`。输入包含旧 PD 的 id、hierarchy、main_definition_bs、supply_mode 和 service_catalog。返回候选 PL、parent、供给字段和完整服务标识。按服务标识更新引用，企业政策另由 TC 维护。缺少主责或条目时停止转换。此函数不写源库，也不推断内部实现。

## 外采短信

```yaml
supply_mode: procured
provider: Vendor
evidence_refs: '[{"kind":"purchase_contract","ref":"合同1"},{"kind":"acceptance","scope":"国内","ref":"验收1"},{"kind":"service_record","scope":"国内","ref":"回执1"}]'
```

查 PL-SMS 的 supply。采购合同只证明 procurement_confirmed。接入验收与服务凭证按 scope 精确匹配，交集列入 verified_scopes，仅一侧有凭证的范围列入 unverified_scopes。usage_status 仅说明是否存在已证实范围。无须登记供应商内部 SYS。凭证引用由责任方核实。
