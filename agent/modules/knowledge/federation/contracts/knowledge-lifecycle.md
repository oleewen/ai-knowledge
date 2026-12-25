# 流程知识的核实与归档

在 v2 四层联邦中，企业库定义 BS，业务库的 BP 用 `main_definition_bs` 指向所属 BS。一个 SOLUTION 可跨多个 BS。每份阶段 JSON 记录一个 SOLUTION、一个 BS 下一个 BP 的候选，保存在正式知识目录之外。

```json
{
  "solution": "SOLUTION-7",
  "bs": "BS-SALE",
  "process": "BP-SALE",
  "requirement": "人工复核",
  "effective": "2027-01-01",
  "approved_by": "业务主管",
  "evidence": [
    {"kind": "policy", "ref": "制度#3"},
    {"kind": "interview", "ref": "访谈#2"},
    {"kind": "system", "ref": "SYS-FF"}
  ],
  "conflicts": [],
  "deployment": "SYS-FF@v7/prod",
  "operation": "业务流水#8",
  "manual_difference": "夜间仍走纸单"
}
```

`enterprise_target` 表示企业下达的目标。制度、目标和访谈的 ref 是经责任方复核的材料定位符，材料更新须同步更新阶段记录。system 的 ref 必须解析到系统或应用库的 v2 主定义。部署和业务运行分别记录已核实的凭证，缺省为未知。批准要求不会自动生成实际证据。缺批准人、有效日期、要求、证据或存在未 CLOSED 的冲突时保留候选。证据不足用 `evidence_insufficient: true` 标记。

新流程另提供 `draft`，值为完整 v2 BP ontology 对象，含匹配的 id、main_definition_bs 与步骤。已有 BP 仅更新对应方案的归档记录，流程结构变更需另行审查。

```python
from modules.knowledge.federation.knowledge_lifecycle import inspect_solution, archive

# docs 按 enterprise、business、system、application 映射到各库 docs 的 Path。
# sale 与 ship 是阶段 JSON 的 Path。
rows = inspect_solution(docs, "SOLUTION-7", [sale, ship])
review = rows["BS-SALE"]["BP-SALE"]
# 仅在责任方核实该版本后，传入当次授权和三级冲突扫描结论。
result = archive(docs, sale, authorized=authorized, gate=gate,
                 revision=review.get("pending", review)["revision"])
current = inspect_solution(docs, "SOLUTION-7", [sale, ship])
```

仅布尔授权为真、门禁 PASS 且候选已核实时允许写入。调用方负责取得授权、核实材料真伪和执行冲突扫描。返回 BLOCKED、RECHECK、ARCHIVED 或 DUPLICATE。BP 的 `solution_facts` 为按 SOLUTION 索引的 JSON 字符串，摘要从主定义即时派生。重查须提供当前材料，缺来源、阶段内容变化或被引用的系统文档变化时保留旧事实并标记 RECHECK。新候选见 pending，复核后用新版 revision 归档。
