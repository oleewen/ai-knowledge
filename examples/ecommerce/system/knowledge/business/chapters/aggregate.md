## 订单聚合
- 类型: AGG
- ID: AGG-ORDER
- 宿主: BC-ORDER
- 关系 object: BO-ORDER

## 取消行为
- 类型: AB
- ID: AB-CANCEL
- 宿主: AGG-ORDER

原子更新订单状态和取消记录。
