# docs-build 工作流

主线：写前澄清 → 读取已归档 knowledge → README → 预检 → 归并导航 → 终检 → 烤干。门禁见 [gates.md](gates.md)。

验收以[统一校验规范](../../../modules/platform/validation/contracts/quality.md)为准。校验入口接共享核心并按五态报告；完整宿主身份、消费派生仍需补核；事实真实性由写前冲突门禁负责，未执行不当作通过。

## 前置与参数

从目标仓读 `.docsconfig`，解析文档根、知识层与 Agent 树；主 `{DOC_DIR}/INDEX-GUIDE.md` 必须存在。元库 `KNOWLEDGE_TYPE=meta` 时以已选定四层目录定目标层；其余不明先澄清。

业务事实输入只基于 `{DOC_DIR}/knowledge/**` 的已归档章节与实体；未归档的 `knowledge/overview/**` 不是已确认事实。收到用户明确选择的已归档章节锚点时，可由该章节独立提炼首次实体（首次实体）；已有实体变更须核实依据、裁决冲突并取得授权。未裁决冲突不得写入。构建失败续做时先核对变化范围再重试，不把既有章节当作已完成实体。章节省略某条描述时保留对应实体事实（章节省略），明确撤回与删除须单独裁决并取得删除授权。`solutions/`、`ideas/`、`analysis/`、`features/`、`requirements/` 等原始资料目录只通过 [docs-extract](../../docs-extract/SKILL.md) 进入 overview，再由 [docs-archive](../../docs-archive/SKILL.md) 归档到 knowledge；docs-build 不直接读取。

以下为 **Agent 会话选项**（非实体提取 CLI）；校验器另支持 `--perspectives`：

| 选项 | 默认 | 行为 |
| --- | --- | --- |
| `--perspectives` | `application,data,business,product` | 可加 technical；按所选视角处理本层实体 |
| `--skip-existing` | `true` | 仅跳过已确认 knowledge 快照未变的实体；知识快照变更或无法判断时重核实 |
| `--confidence-threshold` | `medium` | high / medium / low；见 [builtin-config.md](builtin-config.md) |
| `--emit-report` | `false` | 开启时写当前视角 `extraction_report.md`；关闭不免除持久证据登记 |

已明确选项直接采用。技术视角未选中时不自动扩批；本层无实体的视角保留说明，不补造。

## 当前单元

1. **写前澄清**：按 gates 列公共六项、预期增删改完整身份与路径。单元可按视角、路径组或实体集合划分。
2. **知识定位**：按 [extraction-rules.md](extraction-rules.md) 查当前视角；默认顺序应用→数据→业务→产品→技术。只读 knowledge 已归档章节与实体，只引用其他批次已有身份；要改其他批次先回范围确认。知识快照核对留在会话预览/确认材料，不写正文证据段 — [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。
3. **写实体**：先执行共享写前事实冲突门禁，记录 `facts.conflict_check` 并闭合全部冲突；再核 knowledge 快照与待写文件版本指纹后保存。授权删除时保留依据与依赖处置，不伪造删除后哈希。
4. **同步 README**：遵 [readme-fill-spec.md](readme-fill-spec.md)。
5. **归并前预检**：统一校验与导航专属检查；补核未执行身份检查与未闭合跨库关系。失败先修当前单元，不写导航。
6. **归并**：按 [consolidation-spec.md](consolidation-spec.md) 预览并更新层根 INDEX 导航块。
7. **终检与烤干**：完整模式结构校验 → [quality-checklist.md](quality-checklist.md) + 共享受众；收敛后停等动作。终检后唤起 `/docs-ontology validate`（warn-only）；`conforms=false` 或 `stale` 只告警，不阻断本单元完成。

任一步部分失败：记录实际状态并停推；保留已验收章节和未核验待办；恢复时先重读章节、实体、证据与引用快照，再只处理未完成环节。恢复只限能证明未被后续编辑的本轮差异 — [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。

```bash
bash "$SKILL_DIR/scripts/validate-extraction.sh" --entities-only --perspectives application
# 按 consolidation-spec 生成导航后：
bash "$SKILL_DIR/scripts/validate-extraction.sh" --perspectives application
```

`SKILL_DIR` = 已核实技能绝对目录；在目标仓执行。校验路径来自 `.docsconfig`。元库须同时传 `--layer <逻辑层> --bundle <文档根>`。独立检查可用 [validate-knowledge.sh](../../../dev/tooling/tools/validate-knowledge.sh)；勿因此自动迁移或刷新文档入口。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；可开下一批次 |
| `M` | 按反馈修订当前单元 |
| `G` | 深烤当前单元 |
| `S` | 精简当前单元（链 simplify 原则） |
| `F` | 结束本技能回合（不等于剩余意图已批） |

## 实体与章节交接

遵守 [实体事实与章节摘要](../../../modules/knowledge/ontology/model/contracts/governance.md#实体事实与章节摘要)。收到 archive 交接时，读同一 TODO 的实体、依据、章节与 overview 行；独立核实证据与授权，不把 overview 候选当事实。失败时续写依赖状态，原 overview delta 留给 archive。

| 摘要状态 | 交接 |
| --- | --- |
| 已有对应 overview 待归档项 | 交 archive 重读后接续章节归档 |
| 只有既有章节摘要需修正，无待归档 overview | 交 docs-revise，不伪造 overview 条目 |
| 未发现受影响摘要 | 报告已检查范围与依据，不新增空交接 |

复用 [TODO 协议](../../../modules/core/collaboration/contracts/todo.md)：发起方登记，接手方续写同一项。交接不扩展写入授权。摘要未同步核验、用户未确认前不勾销整项。

## 交付

报告实际变更、实体版本证据、分项校验状态及未闭合依赖。未开提取报告时在会话说明增量；持久证据登记仍须完成。跨库反向边无授权时列待办。外库不可读可报「本地通过、跨库待核实」，相关删除/迁移/注销不得闭环。
