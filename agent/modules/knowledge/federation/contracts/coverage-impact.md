# 按场景验收与反查退款影响

在 v2 业务库 docs 上调用 `modules.knowledge.federation.coverage_impact`。显式传入本次检索的系统、应用 docs。baseline 标识本次读取的版本，调用方负责检出对应版本。结果保留来源、可读库、日期和范围，不能据此认定未登记的库均已覆盖。

## 场景验收

`assess(root, "SCN-SEAL", "本地", baseline="v2.1", day="2026-07-01", scope={"region":"CN"}, consumers=roots)` 沿[五视角和质量分担](perspectives-quality.md)读取场景、活动和实际产品。数字为实际选用产品的步骤数。仅人工且未选产品时系统无需承接。场景履责和各 NFR 的分担结果分别保留。

在 SCN 的 quality_requirements JSON 中追加目标证据。下例依次表示已有签收、审计缺口、归档未知和有据豁免。

```json
{"targets":{"sign":{"fulfilled":"签收单"},"audit":{"gap":"检查确认未审计"},"file":{},"paper":{"exempt":"制度豁免"}}}
```

同一目标同时有满足和缺口证据时为部分承接，进入两列。豁免与其他证据冲突时待核实。每条 nfr 可内嵌 `"exception":{"approved":true,"scope":{"region":"CN"},"valid_from":"2026-07-01","valid_until":"2026-07-31"}`。仅实测超标时考虑例外，批准维度须全部命中，含首尾日期。到期按实测复评。多条要求按不符合、待核实、例外符合、符合的优先级汇总。

## 退款影响

`impact(root, roots, "BR-REFUND", baseline="R1", day="2026-07-01", amount=4000, scope={"region":"CN"})` 复用[条款与授权](system-controls.md)。SR 的 rule_statements 用 owner、decision、evidence 记录治理责任、决定和判断依据。系统与生效政策判断不同时保留两者并标记 modify。缺失执行入口时保留声明并列出未知边界。

SYS 在 quality_requirements 中按基线和范围声明本库消费者，可沿数据、外部交接、事件和通知连续反查。

```json
{"impact_reviews":[{"baseline":"R1","scope":{"region":"CN"},"source":"EVT-SCHEDULED","consumer":"UC-NOTIFY","status":"verify_only","basis":"退款通知回归"}]}
```

依稳定身份去重防环。modify 表示修改，verify_only 表示仅回归，no_impact 表示确认无影响。无依据、未核实或结论冲突时保留 unverified。示例与归档重查见 `agent/dev/integration/test_coverage_impact_18.py`。
