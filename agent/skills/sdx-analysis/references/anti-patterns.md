# sdx-analysis 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 用户要 FEATURE/PRD/ASD 等却强制先写 ANALYSIS | [SKILL 边界](../SKILL.md)；走对应技能 |
| 公司域架构当 ANALYSIS | [sdx-domains](../../sdx-domains/SKILL.md) |
| 解决方案七章当 ANALYSIS | [sdx-solution](../../sdx-solution/SKILL.md) |
| 参数向导反复确认，或用模板覆盖已有内容 | [workflow](workflow.md) |
| 用 F 重写已确认前文，或回改后沿用旧确认 | [单元推进协议](../../../modules/core/collaboration/contracts/unit-cycle.md) |
| 业务 Qn、技术 ADR 和研发线索混为一表 | [gates](gates.md) |
| 为业务可读丢失数值承诺，或把需求写成已有事实 | [质量清单受众要点](quality-checklist.md)、[写作判断](core-concepts.md#写作判断) |
| 「脚本退出 0」当业务共识，未核实便全勾 §7.4 | [质量清单](quality-checklist.md) |

不恢复已移除的 HTML gate、CONFIRMED 或写前 hook 流程。
