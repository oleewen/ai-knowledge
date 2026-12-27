---
ontology:
  version: 1
  model_version: v2
  id: "SR-CANCEL"
  type: "System Rule"
  title: "订单取消条件"
  description: "按本人权限、发货状态和原支付状态分流。"
  tags: ["product", "SR"]
  timestamp: "2026-12-27T14:40:00+08:00"
  hierarchy: "SR"
  rule_statements: '{"clauses":{},"basis":"FT-CANCEL R1、R2","uc":"UC-CANCEL","entry":"AC-CANCEL","condition":"本人且未发货，待支付或已支付","result":"提交取消，按原支付状态决定退款","exception":"越权或状态不符则拒绝"}'
---
<!-- markdownlint-disable-next-line MD025 -->
# 订单取消条件

## 关系

- parent: [PD-EXAMPLE](../../PD/PD-EXAMPLE/PD-EXAMPLE.md)

## 跨视角

- (none)

## 详细说明

订单必须属于当前买家、尚未发货且处于待支付或已支付。否则拒绝，无写入。重放已成功的同一请求，核实本人后返回原记录。未支付免退款，已支付按原请求号查证，库存释放两者均需核对。
