# 订单服务

## 订单与交付
- 类型: BD
- ID: BD-EXAMPLE

## 核实订单状态
- 类型: EC
- ID: EC-EXAMPLE
- 关系 domain: BD-EXAMPLE

## 组织订单交付
- 类型: EC
- ID: EC-DELIVERY
- 关系 domain: BD-EXAMPLE

## 回传包裹签收
- 类型: EC
- ID: EC-SIGN
- 关系 domain: BD-EXAMPLE

## 传递交付通知
- 类型: EC
- ID: EC-PLATFORM
- 关系 domain: BD-EXAMPLE

## 零售
- 类型: BU
- ID: BU-EXAMPLE
```yaml knowledge
attributes: {independent: true}
```
