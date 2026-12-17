# docs-revise 工作流

主线：读取收口 → 定向修改 → 验证烤干 → 候选与下一批。门禁见 [gates.md](gates.md)。

## 1. 读取与收口

范围明确时，直接读取清单内路径及适用仓库契约；仅路径不明时才定位候选。确定改动摘要、语义边界、关联策略和起始单元。

按 [范围模板](../assets/docs-revise-scope-ack-template.md) 输出公共六项，标明「当前阶段：意图澄清」。单点修复可用一屏摘要。未获写前确认不写入；已有确认见 gates。意图多解时见 [brainstorming-integration.md](brainstorming-integration.md)。

## 2. 定向修改

只修改确认的单元；先核对上下文，再应用替换或纠错。保留原读者口吻及任务无关结构，写作遵循 [精简原则](../../../modules/core/writing/contracts/simplify.md)。

涉及路径或标题时检查受影响引用。先判定语义变化：事实、属性、关系或术语含义变化执行共享冲突扫描；纯排版、错字、链接或格式修正须用 diff 证明无语义变化并记 `NOT_APPLICABLE`。若修复需扩大清单，先报告候选和影响再确认；不要为清旧词而改历史引文、代码协议或异义用法。

## 3. 验证与烤干

| 对象 | 写后默认 |
| --- | --- |
| 主文件、关联批次、回链修复批次 | 必须烤干 |

按 [quality-checklist.md](quality-checklist.md) 查实际改动。烤干中修订后，依共享推进协议做本轮 hunk 的 simplify 遍，再回烤干；次数、豁免和空 diff 以共享协议为准。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；可开下一批（须新澄清） |
| `M` | 按反馈修订当前文件/批次 |
| `G` | 深烤当前单元 |
| `S` | 暂停/精简当前单元（共享暂停契约） |
| `F` | 结束本技能回合（不等于剩余候选已批） |

## 4. 候选与下一批

在已获准检索范围内，按 [related-doc-discovery.md](related-doc-discovery.md) 与 [semantic-keyword-discovery.md](semantic-keyword-discovery.md) 发现候选。记录路径、同概念证据、建议改动或保留理由。

标明「当前阶段：烤干」，报告已改文件、验证结果、剩余候选与覆盖限制。收敛后停等动作；获准推进后下一批重新走意图澄清。整篇重组或 SSOT 去重 → docs-simplify。
