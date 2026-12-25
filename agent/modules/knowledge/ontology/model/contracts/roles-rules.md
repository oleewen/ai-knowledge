# 职责角色与金额复核

[四层治理](governance.md)中的业务库使用 v2。以下金额和日期仅供测试。

RR 用 description 描述职责，authority 明确业务权限，operation_scope 列操作，
data_scope 限定可处理的数据。三项权限字段均为必填字符串。例如 RR-AUDIT
负责退款审核，可复核或驳回本区域订单。ACT 用 responsible_role 引用 RR，
用 execution_actor 记录人员、组织、服务或自动执行方。换人只改执行映射。

独立 BR 由政策制定方维护。各业务库 ACT 的 independent_rule 指向同一 BR，
局部要求写在该 ACT 的 restrictions（如附退货单）。局部要求仅展示，不改写金额标准。
金额复核的 ontology 字段示例如下，其他政策的 rule_statements 可保留文本。

```yaml
policy: amount_review
rule_statements: '[{"approved":true,"effective_from":"2026-01-01","effective_to":"2026-06-30","threshold":5000,"applicable_scope":{"region":"CN"}},{"approved":true,"effective_from":"2026-07-01","threshold":3000,"applicable_scope":{"region":"CN"}}]'
```

从 `modules.knowledge.federation.roles_rules` 导入以下公开入口，目录参数为业务库 docs 的 Path。

- `query_role(owner, "RR-AUDIT")` 返回权限和本库各活动的执行方。
- `query_review([owner, returns], "BR-REFUND", "2026-07-01", 4000, {"region": "CN"})`
  返回 3000 元门槛、需要复核和两库中引用该规则的活动、角色与局部要求。前一天无需复核。

按非负整数元比较，达到门槛即需复核。日期含首尾，省略截止日表示持续有效。
仅 approved 为 true 的条款参与判断。范围按维度逐项相等匹配，空对象覆盖所有范围。
缺维度时返回 UNVERIFIED，无适用条款时返回 NOT_APPLICABLE，两者的 review_required 均为空。
重复主定义或多个有效条款同时命中时报错。反查仅覆盖传入的库，不证明系统已执行。
