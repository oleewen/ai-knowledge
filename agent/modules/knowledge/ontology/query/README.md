# ontology/query · 只读查询门面（目标态）

> **定位**：依赖 Model 与 Storage 公开只读接口，按实体、遍历、检索、统计、溯源、SPARQL 与结果契约组织。Storage 提供 FTS 匹配与评分；Query 负责过滤与排序。
> **边界**：禁止直接依赖私有表结构；不得调用写入接口或 Engine 推理；不替代领域事实核验。

## 文件级目标目录树

```text
agent/modules/knowledge/ontology/query/
├── README.md        # 包边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── entity/          # 实体读取、类型/关系投影
├── traverse/        # 相邻、路径与图遍历
├── search/          # 全文检索过滤、排序与覆盖范围
├── stats/           # 统计与覆盖指标
├── provenance/      # 溯源查询
├── sparql/          # 本地只读 SPARQL（声明式能力集，有界求值）
├── result/          # 结果契约、分页与错误语义
└── tests/           # 查询语义、覆盖不足、只读性与兼容
```

## 公开输入输出

- 输入：模型/存储公开句柄、实体或关系查询、检索词、统计范围、只读 SPARQL。
- 输出：结构化结果、覆盖范围与未解析/不可读目标、来源/审计信息；明确标注结果覆盖不足，不得宣称全量。
- 版本：查询接口/结果 Schema 版本独立于包版本与存储格式版本；SPARQL 能力范围显式声明。当前支持 BGP、SELECT/ASK/CONSTRUCT、GRAPH、ORDER/LIMIT/OFFSET、FILTER、OPTIONAL、UNION、MINUS、BIND、VALUES、DISTINCT/REDUCED、聚合、属性路径、ORDER 表达式与 FROM/FROM NAMED；SERVICE、UPDATE、Graph Store Protocol 与子查询（SUBQUERY）仍拒绝，不宣称完整 SPARQL 1.1。

## 依赖与独立升级验收

- 依赖 `knowledge/ontology/model` 与 `knowledge/ontology/storage` 的公开只读接口；不得依赖 Engine、CLI、Skill 或私有表。
- 查询无需 Engine；Storage 的 FTS 负责匹配/评分，Query 负责过滤/排序。
- 验收：只读查询、覆盖不足报告、存储/模型版本兼容、私有表依赖阻断；可点击链接只指向现存文件。

## 企业价值交付责任

[公开查询](value_responsibility.py)读取带 `.docsconfig` 的企业库。先用联邦校验确认主定义和双向关系。VC 用 `children` 列出 VS，每条 VS 用 `parent` 指回 VC。例如国内退款和跨境退款共享清算能力，分别由国内组和跨境组负责。

```python
from modules.knowledge.ontology.query.value_responsibility import query

query(enterprise, "VC-ORDER")                # 整体责任和各条流
query(enterprise, "VS-ORDER")                # 国内退款的端到端责任
query(enterprise, "VS-ORDER", "review")      # 按宿主和局部标识查复核阶段
query(enterprise, "EC-SETTLE")               # 反查依赖清算能力的阶段
```

VC 的 `responsibility_org` 表示整体结果责任。VS 的 `trigger`、`target`、`outcome` 分别记录触发者、接收者、最终价值。端到端责任用 `end_to_end_owner` 记录一个组织，已有 `responsibility_org` 或 `responsible_org` 时只能保留一项。VS 的 `stages` 为 JSON 数组字符串，以下是其中一个阶段。

```json
{
  "id": "review",
  "participants": ["BU-RETAIL"],
  "inputs": ["退款申请"],
  "outputs": ["退款指令"],
  "incremental_value": "确认可退金额",
  "entry_condition": "已受理",
  "exit_condition": "复核通过",
  "handoff": "转清算",
  "required_ec": ["EC-SETTLE"]
}
```

阶段可用 `stage_owner` 指定责任组织。未指定时查询返回空值。参与 BU、所需 EC 和流负责人均不决定阶段责任。反查结果只表示阶段依赖，不能据此判断 EC 分配主责。

## 业务解决方案建库与能力反查

[建库检查与反查](solution_bootstrap.py)只使用明确标为 v2 的 BS 分配。EC、BD 和一级子域沿用未换义主定义的读取规则。正式绑定前先检查当前 BS。其他方案可以暂未建库。联邦校验在绑定逻辑库或进入 ready、active 时核对前置条件。

```python
from modules.knowledge.ontology.query.solution_bootstrap import check, responsibility

check(enterprise, "BS-LOGISTICS")  # 查看 status、missing、library 和参与方
responsibility(enterprise, "EC-SETTLE", "VS-ORDER", "review")
```

在上例 VS 的 review 阶段增加 `"service_scope": "国内"`。阶段的 required_ec 和 handoff 分别说明所需能力与交接。以下为 BS 的 ontology 字段节选。

```yaml
  responsibility_org: "共享中心"
  service_scope: "国内退款"
  effective_standard: "退款规范"
  ec_assignments: '[{"ec":"EC-SETTLE","role":"主责","organization":"清算组","scope":"国内","service_users":"买家","requirement":"当日到账","vss":"VS-ORDER#review"}]'
  library_binding: "LIB-REFUND"
```

企业维护 BD 和各级 BSD。分配引用 EC，沿其唯一的 `maps_to` 取得责任域，禁止重复登记 `domain`。主责组织唯一，组织改组沿用 BS 和逻辑库标识。共享组织可省略 BU，多方参与可加 `applies_to_bu: ["BU-RETAIL", "BU-PAY"]`。逻辑库绑定可省略，已有 library_id 时不可再写 library_binding。

ec_assignments 是 JSON 数组字符串。`check` 返回的 `domains` 分列主责 `primary`、协同 `collaborators` 和使用 `usage`。承担域 `assumed` 只合并主责与协同，按领域 ID 去重。服务范围按 scope 精确匹配，必要时用 vss 限定宿主与阶段。反查用 `excluded_users` 单列使用方，遇到多个主责时返回 UNVERIFIED 和候选，需核实范围。企业标准的有效性由责任方确认，工具检查登记情况。
