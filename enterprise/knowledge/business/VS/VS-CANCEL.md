---
ontology:
  version: 1
  model_version: v2
  id: "VS-CANCEL"
  type: "Value Stream"
  title: "取消到退款"
  description: "售后组负责从买家申请取消到退款到账的端到端交付。"
  tags: ["business", "VS"]
  timestamp: "2026-12-27T13:40:00+08:00"
  hierarchy: "VS"
  trigger: "买家申请取消"
  target: "买家"
  outcome: "退款到账"
  end_to_end_owner: "售后组"
  stages: '[{"id":"cancel","participants":["买家","客服专员"],"stage_owner":"订单组","inputs":["取消申请"],"outputs":["退款指令"],"incremental_value":"确认退款资格","entry_condition":"买家申请取消","exit_condition":"订单已取消","handoff":"结算组接收退款指令","service_scope":"订单服务","required_ec":["EC-EXAMPLE"]},{"id":"refund","participants":["结算专员","买家"],"stage_owner":"结算组","inputs":["退款指令"],"outputs":["到账回执"],"incremental_value":"买家收回款项","entry_condition":"退款指令已核准","exit_condition":"退款到账","handoff":"买家收到到账通知","required_ec":[]}]'
---
<!-- markdownlint-disable-next-line MD025 -->
# 取消到退款

## 关系

- parent: [VC-EXAMPLE](../VC/VC-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

售后组对退款到账负责。结算组接收退款指令，买家收到到账通知。
