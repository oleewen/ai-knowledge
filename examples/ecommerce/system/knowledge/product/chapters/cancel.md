## 订单产品
- 类型: PD
- ID: PD-ORDER
- 宿主: SYS-ORDER
- 关系 line: PL-ORDER

## 取消功能
- 类型: FT
- ID: FT-CANCEL
- 宿主: PD-ORDER
- 关系 supports: SC-CANCEL

## 买家取消订单
- 类型: UC
- ID: UC-CANCEL
- 宿主: FT-CANCEL
- 关系 uses: AC-CANCEL
