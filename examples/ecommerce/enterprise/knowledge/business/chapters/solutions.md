# 订单服务分配

四个方案同属示例零售集团，均适用示例订单交接标准（按订单号核对交接结果）。下列三条旧使用只保留检索与追溯依据，未核实为指定消费。

## 交易
- 类型: BS
- ID: BS-EXAMPLE
- 属性 owner: 交易中心
- 属性 goal: 核实订单状态
- 属性 boundary: 确认购买和取消时核实订单状态，向买家展示交付进度。
- 属性 enterprise_parent: 示例零售集团
- 关系 participants: BU-EXAMPLE
```yaml knowledge
attributes:
  allocations:
    - {capability: EC-EXAMPLE, role: primary, scope: 订单服务, organization: 交易中心, team: 订单组, customer: 买家, requirements: 确认订单状态后再交接}
```

订单服务旧使用 EC-DELIVERY，订单组向买家展示交付进度。
确认购买和取消时核实订单状态，向买家展示交付进度。在交易业务库按归属方案“交易”反查业务流程和产品线，分别打开“买家取消订单”和“订单产品线”。履约方 BS-FULFILLMENT 核对物流方 BS-LOGISTICS 的签收凭证。公共通知平台由 BS-TECH 提供，交易仅订阅通知。

## 履约
- 类型: BS
- ID: BS-FULFILLMENT
- 属性 owner: 履约中心
- 属性 goal: 完成交付
- 属性 boundary: 组织已确认订单的交付，取得签收凭证后完成履约。
- 属性 enterprise_parent: 示例零售集团
- 关系 participants: BU-EXAMPLE
```yaml knowledge
attributes:
  allocations:
    - {capability: EC-DELIVERY, role: primary, scope: 订单服务, organization: 履约中心, team: 仓配组, customer: 买家, requirements: 跟踪交付直至签收}
```

订单服务旧使用 EC-SIGN，仓配组为买家核对签收凭证。

## 物流
- 类型: BS
- ID: BS-LOGISTICS
- 属性 owner: 物流中心
- 属性 goal: 回传签收记录
- 属性 boundary: 安排包裹配送，向履约方回传签收记录。
- 属性 enterprise_parent: 示例零售集团
```yaml knowledge
attributes:
  allocations:
    - {capability: EC-SIGN, role: primary, scope: 订单服务, organization: 物流中心, team: 配送组, customer: 仓配组, requirements: 按包裹回传签收凭证}
    - {capability: EC-DELIVERY, role: collaborator, scope: 订单服务, organization: 物流中心, team: 配送组, customer: 仓配组, requirements: 接收配送任务并反馈进度}
```

## 技术服务
- 类型: BS
- ID: BS-TECH
- 属性 owner: 平台中心
- 属性 goal: 传递通知
- 属性 boundary: 提供公共通知平台，传递交付进度和签收通知。
- 属性 enterprise_parent: 示例零售集团
```yaml knowledge
attributes:
  allocations:
    - {capability: EC-PLATFORM, role: primary, scope: 订单服务, organization: 平台中心, team: 通知组, customer: 订阅方, requirements: 保存通知回执}
    - {capability: EC-DELIVERY, role: collaborator, scope: 订单服务, organization: 平台中心, team: 通知组, customer: 仓配组, requirements: 发送进度通知}
```

订单服务旧使用 EC-SIGN，通知组面向订阅方按签收记录发送通知。
