## 订单系统
- 类型: SYS
- ID: SYS-ORDER
- 宿主: BS-EXAMPLE

## 订单上下文
- 类型: BC
- ID: BC-ORDER
- 宿主: SYS-ORDER
- 关系 maps_to: BSD-EXAMPLE

## 订单应用
- 类型: APP
- ID: APP-ORDER
- 宿主: SYS-ORDER

## 订单服务
- 类型: MS
- ID: MS-ORDER
- 宿主: APP-ORDER
- 关系 context: BC-ORDER

## 取消订单
- 类型: SC
- ID: SC-CANCEL
- 宿主: SYS-ORDER

## 处理取消请求
- 类型: AC
- ID: AC-CANCEL
- 宿主: APP-ORDER/MS-ORDER
- 关系 supports: SC-CANCEL
- 关系 behaviors: AB-CANCEL

C01 按订单号核验本人权限和可取消状态。失败时拒绝且无写入。
C02 提交后按预占号请求释放，仅库存方可改库存。重复投递只释放一次，超时查证后补偿。
C03 已支付时按原退款请求号申请退款，未支付豁免。支付方执行退款，订单方无权写支付账。
