# 从售后步骤查系统承接

在 v2 联邦中，国内库 SYS-FF 和国际库 SYS-WORLD 各自用 implements_to 指向 PD-RETURN。PD 可没有实现系统。PD 的 uses_to 只说明消费。每个系统库的 PM 用 parent 直接指向 PD。按该库唯一 SYS 确定维护方。主产品缺失时校验报告待核实，查询拒绝推断。多个主产品或把 SYS 当 PM 的父级会导致校验失败。

## 声明实际承接

在[流程](process-activity.md)的 BP-RETURN#cn 执行步骤选用 PD-RETURN，引用 ACT-RETURN。活动的职责角色为 RR-AGENT，主能力为 DC-RETURN。在国内库 UC-FF 的 ontology 中加入以下字段，在关系区写入 `- implements_to: ACT-RETURN`。国际库 UC-WORLD 改用 global 步骤、区域和对应 SC。

```yaml
identity_contract: BI-ORDER
condition: '{"region":"cn"}'
role: RR-AGENT
usage_scope: BP-RETURN#cn
trigger: human
sc_ref: SC-FF
```

SC-FF 在同一系统库用 implements_to 声明对 DC-RETURN 的贡献，也可贡献 TC。应用库的 AC-ETA 用 implements_to 或 supports_to 指向 SC-FF。API 用 implements_to 指向 AC，AC 在同库登记反向 implemented_by。仅有能力贡献时保留服务候选。定时库存释放用 trigger 的 time 值。纯技术缓存刷新可只声明 SC 对 TC 的贡献。纯端侧 UC 设 client_only 为 true，省略 sc_ref。

## 查询与反查

business、domestic、international 和 app 均传入对应逻辑库 docs 目录的 Path。查询限于所列库及其治理上游。BI 取值默认来自显式输入，其他来源需传 sources 字典。

```python
from modules.knowledge.federation.system_delivery import (
    execution_impact, product_systems, service_impact, trace_delivery,
)

roots = [domestic, international, app]
modules = product_systems(business, roots, "PD-RETURN")
view = trace_delivery(business, roots, "PD-RETURN", "SCN-RETURN", "线上",
                      identity="BI-ORDER", values={"region": "cn"},
                      step="BP-RETURN#cn", role="RR-AGENT")
entries = view["matches"]["UC-FF"]["entries"]
uses = service_impact(business, roots, "SC-FF")
affected = execution_impact(business, roots, "APP-FF/MS-PARCEL/API-ETA")
```

缺少身份、步骤或角色时查 candidates 和 gaps。service_candidates 列出尚无直接活动依据的服务。entries 列出已查到的 AC 和 API。反查结果按服务、用例和活动列出声明关系，实际适用性需结合具体身份和路径复核。
