# 五视角与履约时效

在 v2 业务库调用 `perspectives(root, "SCN-SEAL", "本地")`。root 为业务库 docs 目录。沿用[用印流程](process-activity.md)，在 BO-SEAL 的 owner_org 登记档案室，在 SCN-SEAL 的 ontology 增加下列 JSON 字符串。

```yaml
quality_requirements: '{"perspectives":{"business":{"covered":"用印规程"},"product":{"exempt":"仅纸质"},"application":{"exempt":"禁止自动化"},"data":{"covered":"归档制度","gap":"销毁要求"},"technical":{"gap":"审计要求"}}}'
```

每个视角以非空文字引用已核实材料。covered 表示已覆盖，gap 表示待建设，两者并存表示部分覆盖，单独给出 exempt 依据才算有据不适用。缺失、冲突或空依据为待核实。knowledge 汇总适用视角，存在未知时保留未知。

products 按本库 PL 主定义列清单。execution 按 BP#步骤返回模式实际执行方、selected_pl 和步骤内的 takeover（人工接管安排）。digital 计实际选用产品线的执行步骤数，候选不计入，运行证据另查。仅人工且无选用产品可无需系统。dictionary 与 owners 按步骤涉及的 BO 返回 attributes 与信息治理责任。修改主定义后重新查询即可。

## 从业务目标反查系统分担

SCN-ORDER 的同一主题可增加 nfr 数组。每项以场景和稳定 local_id 定位，parts 列业务分工。示例采用耗时上限。

```yaml
quality_requirements: '{"nfr":[{"local_id":"dispatch","condition":"支付成功","start":"支付","end":"启动履约","target":60,"measure":"秒","basis":"履约承诺","parts":["通知","调度"]}]}'
```

SYS-PAY 在系统库声明通知责任，SYS-FF 同样声明调度责任。各自维护依赖和局部结论。

```yaml
quality_requirements: '{"shares":[{"ref":"SCN-ORDER#dispatch","part":"通知","dependency":"支付回执","claim":"达标"}]}'
```

```python
from modules.knowledge.federation.perspectives_quality import quality

report = quality(root, "SCN-ORDER#dispatch", consumers=[system_docs])
```

contributions 列来源系统与分工，missing 列未核实的分工。两项齐全时责任已承接，符合性仍待核实。在业务要求中补入 measured 数值 75 和 end_to_end_evidence 实测报告引用，无例外时判不符合。目标与实测使用同一单位。例外须提供 approved、valid_from、valid_until，查询时传入 at 并按 scope 核对适用范围。
