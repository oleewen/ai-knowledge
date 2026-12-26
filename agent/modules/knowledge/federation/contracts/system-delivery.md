# 从售后步骤查系统承接

业务库的 PL-RETURN 与 PL-PLAN 各用 parent 指向 BS-LOGISTICS，用 supports_to 指向 DC-RETURN。PL-PLAN 可暂时没有产品。国内库 SYS-FF 和国际库 SYS-WORLD 分别用 implements_to 指向本库唯一产品 PD-FF 和 PD-WORLD。两个产品分别用 parent 指向 PL-RETURN。PM 可省，FT 的唯一父级是 PM 或 PD，UC 的唯一父级是 FT。

## 声明实际承接

在[流程](process-activity.md)的 BP-RETURN#cn 执行步骤选用 PL-RETURN，引用 ACT-RETURN。活动的职责角色为 RR-AGENT，主能力为 DC-RETURN。在国内库 UC-FF 的 ontology 中加入以下字段，在关系区用 implements_to 声明 ACT-RETURN，在跨视角区用 uses_to 声明 AC-ETA，AC-ETA 用 used_by 回指 UC-FF。国际库 UC-WORLD 改用 global 步骤、区域和对应 SC。

```yaml
identity_contract: BI-ORDER
condition: '{"region":"cn"}'
role: RR-AGENT
usage_scope: BP-RETURN#cn
trigger: human
sc_ref: SC-FF
```

SC-FF 在同一系统库用 implements_to 声明对 DC-RETURN 的贡献，也可贡献 TC。系统库的 AC-ETA 用 implements_to 或 supports_to 指向 SC-FF。应用库的 AS 用 implements_to 声明系统库的 AC 和 MS，API 用 implements_to 声明同一 MS 和适用操作。API 默认关联同 MS 的唯一主要 AS，条件分发列出条件、目标和未匹配处理，简单入口凭实现依据豁免。API 用 maps_to 声明适用的 UC。系统库不回写应用库。仅有能力贡献时保留服务候选。定时库存释放用 trigger 的 time 值。纯技术缓存刷新由本系统 AC 支撑 SC，SC 贡献 TC，可无业务 UC。纯端侧 UC 设 client_only 为 true，省略 sc_ref。

## 查询与反查

business、domestic、international 和 app 均传入对应逻辑库 docs 目录的 Path。查询限于所列库及其治理上游。BI 取值默认来自显式输入，其他来源需传 sources 字典。

```python
from modules.knowledge.federation.system_delivery import (
    candidate_lines, contributions, execution_impact, product_systems, service_impact, trace_delivery,
)

roots = [domestic, international, app]
lines = candidate_lines(business, roots, "DC-RETURN")
providers = contributions(business, roots, "DC-RETURN", "SYS-FF")
modules = product_systems(business, roots, "PD-FF")
view = trace_delivery(business, roots, None, "SCN-RETURN", "线上",
                      identity="BI-ORDER", values={"region": "cn"},
                      step="BP-RETURN#cn", role="RR-AGENT")
entries = view["matches"]["UC-FF"]["entries"]
uses = service_impact(business, roots, "SC-FF")
affected = execution_impact(business, roots, "APP-FF/MS-PARCEL/API-ETA")
```

lines 只列候选产品线。trace_delivery 的第三个参数传 None 时从步骤查所有承接产品，匹配项的 line、product、system 分别给出 PL、PD、SYS。缺少身份、步骤或角色时查 candidates 和 gaps。service_candidates 列出尚无直接活动依据的服务。entries 列出已查到的 AC 和 API。反查结果按服务、用例和活动列出声明关系，实际适用性需结合具体身份和路径复核。

providers.local 列本系统直接贡献 DC 的 SC。partners 按协作系统汇总本地 SC 用 uses_to 引用且同样贡献该 DC 的 SC。只贡献相同 DC 不能证明两系统协作。service_impact 返回结构清单，不能当作用例授权。trace_delivery 与 execution_impact 都核对 UC 对 AC 的直接声明和 API 对 UC 的映射，复用 AS 时不会把其他角色的入口并入本条路径。

规则变更用 coverage_impact.impact 查询。调用方按已授权的 docs 路径传 visible_roots，包含业务起点。未指定时按传入库及联邦登记遍历。受限库不进入覆盖列表，unknown_boundaries 的 restricted 提示影响待核实。differences 仅供复核，查询不登记 GAP、不批准例外。
