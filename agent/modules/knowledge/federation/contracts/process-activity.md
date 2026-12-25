# 按场景核对业务流程

v2 业务库从 SCN 选 BP。用 `alternatives` 按模式选一条路径，或用 `composition` 声明依次组合的 BP。两个字段都用 JSON 字符串，选其一。可在不同场景复用同一 BP。新路径不能同时填写旧式 `main_bp` 或场景内的步骤。

## 全人工用印

下列片段分别放进 SCN-SEAL、BP-SEAL 和 ACT-SEAL 的 ontology。用印制度 BR-SEAL、经办角色 RR-CLERK、用印能力 DC-SEAL 和纸质申请 BO-SEAL 各有主定义。申请的转换 stamp 从 pending 到 sealed。

```yaml
trigger: 提交申请
target: 完成用印
context: 线下
expected_outcome: 纸质凭据
success_criteria: 加盖公章
composition: '["BP-SEAL"]'
```

```yaml
steps: '[{"id":"stamp","kind":"execute","act":"ACT-SEAL","actor":"张三","mode":"manual","condition":"已授权","completion":"凭据已签收","next":["done"]},{"id":"done","kind":"terminate","outcome":"完成"}]'
```

```yaml
target: 审批用印
input: 申请
output: 凭据
outcome: 已盖章
digital_limit: 仅人工
principal_dc: DC-SEAL
responsible_role: RR-CLERK
independent_rule: BR-SEAL
object_actions: '{"bo":"BO-SEAL","action":"盖章","transition":"stamp"}'
```

步骤按 BP 和局部 id 定位，顺序由 next 指向。执行步骤可重复引用 ACT。步骤用 responsible_role 限定执行角色，省略时继承 ACT 的职责角色。人工不要求产品线。允许自动签章时，可在执行步骤声明下列候选和模式限定。线上实际使用 PL-B，不能将 PL-A 计入实际使用。模式只可限定 actor、mode 和 selected_pl。BP 或 ACT 的[扩展声明](capability-extensions.md)也必须保留宿主强制 BR。

```json
{"candidate_pl":["PL-A","PL-B"],"mode_map":{"线上":{"actor":"签章服务","mode":"auto","selected_pl":["PL-B"]}}}
```

## 控制与重查

call 指定 bp、trigger、input、output 和 return，返回位置属于调用方。调用不能成环。parallel 的各分支应到达指定 join。branch 和 loop 要有条件和不同去向，loop 要有回路和退出路径。wait、timer 和 exception 写 condition，compensate 写 action，terminate 写 outcome。控制节点不要求 ACT 或 DC。

传入业务库 docs 目录。查询返回模式适用的流程图，保留条件和分支供逐项核对。反查只计入该模式实际选用的产品。

```python
from modules.knowledge.federation.process_activity import impact, replay

step = replay(root, "SCN-SEAL", "本地")["steps"]["BP-SEAL#stamp"]
uses = impact(root, "BO-SEAL#stamp", "本地")
# [("SCN-SEAL", "BP-SEAL#stamp", "ACT-SEAL", "BR-SEAL")]
```
