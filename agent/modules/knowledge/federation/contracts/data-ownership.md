# 数据域与属性组追溯

[四层联邦](federation.md)使用 v2 主定义。系统库唯一维护 DD。知识维护库、属性来源、写入方和消费者分别查询。拆分系统时保留 DD 标识，消费库通过 dependency 登记目标库和 entity_ids。

## 共享存储示例

在 ENT-CUSTOMER 的 ontology 下声明以下字段。ENT-ORDER 可引用同一个 DS-SHARED 和另一个 DD-ORDER。目录位置不决定归属。

```yaml
business_object_ref: BO-ORDER
data_domain_ref: DD-CUSTOMER
store_ref: DS-SHARED
projection_kind: query
attribute_group: '{"phone":{"authoritative_source":"CRM","writers":["客服"],"consumers":["配送"]}}'
```

属性组用非空 JSON 对象表示。每组提供权威来源和非空的写入方、消费方名称数组。AGG、DE、VO 独立声明 business_object_ref。查询投影可以直接引用 BO。TBL-PHONE、PDS-LEVEL 在应用库声明 `projection_target: ENT-CUSTOMER`。API、AC 或 MS 用 `data_evidence: ["read:TBL-PHONE", "write:PDS-LEVEL"]` 分别说明读写。

## 查询

```python
from modules.knowledge.federation.data_ownership import query_lineage

order = query_lineage(business_docs, "BO-ORDER", consumers=[system_docs, app_docs])
impact = query_lineage(system_docs, "DD-CUSTOMER", consumers=[delivery_docs])
```

传入各逻辑库的 docs 路径。models 列出独立领域映射。entities 按 ENT 返回所在库、域及主定义库、存储、属性组和物理读写入口。只评价已声明范围。缺库或 DD 重复时查 gaps 和 unknown_domains，无法确认的 main_library 为空。空读写列表只表示未查到声明。
