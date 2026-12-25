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
