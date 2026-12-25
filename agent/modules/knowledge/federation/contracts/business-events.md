# 业务事件与交接

在 v2 联邦中调用 `modules.knowledge.federation.business_events.query_event`。首参为履约业务库 docs 路径，第二参为 BE 标识。通过 `consumers` 显式传入结算、售后、系统等消费库的 docs 路径。反查只覆盖所给范围。

## 订单签收示例

BE-ORDER-DONE 在 `ontology.handoff_conditions` 中保存以下 JSON 字符串。主题用 BE 和局部键共同定位。产生方、唯一维护方、接收方分别引用企业 BS。交接凭据和线下事实凭据分别声明。

```json
{
  "producer": "BS-LOGISTICS", "objects": ["BO-ORDER"],
  "condition": "signed", "aggregation": "all", "impact": "允许结算",
  "credential": "纸质签收单",
  "topics": {
    "pay": {
      "owner": "BS-LOGISTICS", "receiver": "BS-SETTLE",
      "mapping": {"region": "area"}, "credential": "签收回单",
      "entry": "全部签收", "deadline": "24h", "acknowledgement": "回执",
      "failure": "超时退回", "transfer": "确认后移交", "completion": "结算方入账"
    }
  }
}
```

结算 SCN 的同名字段保存 `{"event":"BE-ORDER-DONE","receiver":"BS-SETTLE","topic":"pay","confirmation":"回执-1"}`。只订阅事实的售后 SCN 可省略主题和确认。系统 EVT-SIGNED 通过 `ontology.source_ref` 单侧引用 BE-ORDER-DONE。

```python
result = query_event(docs, "BE-ORDER-DONE", consumers=[settlement, system],
                     order="O1", expected=["A", "B"],
                     reports=[("O1", "EVT-SIGNED", "A", "signed"),
                              ("O1", "纸质签收单", "B", "signed")])
```

调用方提供已核实的订单包裹清单与报送记录。逐条核对订单、来源、包裹及状态。`confirmed` 给出去重包裹，非空清单全部满足且产生方和对象可解析时 `established` 为真。线下可仅用显式凭据。`status` 和 `gaps` 单独反映证据范围与交接确认缺口。身份映射、时限与凭据供核对，查询不执行转账或鉴定凭据真伪。
