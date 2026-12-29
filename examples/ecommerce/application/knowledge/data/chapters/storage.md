## 订单表
- 类型: DS
- 属性 subtype: TBL
- ID: DS-ROW
- 宿主: APP-ORDER
- 关系 store_ref: DS-ORDER
- 关系 carries: ENT-ORDER
## 订单快照
- 类型: DS
- ID: DS-CACHE
- 宿主: APP-ORDER
- 关系 carries: ENT-ORDER
