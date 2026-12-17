# sdx-analysis 推进协议（binding）

本文件只定义七章 ANALYSIS 的本地绑定；步骤与路径见 [workflow.md](workflow.md)。误用见 [anti-patterns.md](anti-patterns.md)。

## 共享协议

| 契约 | 用途 |
| --- | --- |
| [意图澄清](../../../modules/core/collaboration/contracts/clarify.md) | 当前段写前公共六项与授权 |
| [单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) | `C/M/G/F`、批确认、前文保护、回改重开；sdx 无 S |
| [烤干](../../../modules/core/collaboration/contracts/grilling.md) | 写后缺口检查与收敛 |
| [SDX-ADR](../../../modules/sdx/decision/contracts/lifecycle.md) | 技术决策生命周期、复用、冲突与登记 |

沿用用户对当前范围已明确的参数和授权；不因换工具或进入下一步而重复索取。`F` 本身仍不等于剩余意图已批确认，其行为以共享推进协议为准。

## 当前段

一个章或子章；默认模板顺序，也可按用户指定跳转。写后默认表仅维护在 workflow。公共六项之外，按需补充 `depth`、章节范围、表达粒度及本段依赖的已确认前提。

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 目标、范围、承诺、术语、业务取舍、风险、里程碑、切换方案或技术选型变化 | 给结论、推荐与数字选项，获确认后再改 |
| 前文回改导致当前段前提变化 | 按共享协议重开 |
| 当前段未收敛 | 不自动推进 |
| 未提供的目标数值、时限、收益和职责 | 显式标缺口；标注缺口 ≠ 已通过验收 |
| 层级非 system/application | 说明分流；不改配置绕过 |

## 技术决策绑定

ADR 的创建、复用及冲突处理沿用共享协议；七章正文落点以本绑定与 [模板](../assets/analysis-template.md) 为准：

| 类型 | 落点 |
| --- | --- |
| 业务、范围、优先级取舍 | §5.2 Qn，区分待确认与已决策 |
| 有持久后果的技术/架构选择 | ADR + CONTEXT；§5.2 表后链接真实 CONTEXT |
| 尚未形成决策的技术线索 | §7.3，标「待研发确认」 |

无新技术决策时不强建 ADR、空台账或悬空链接；已有适用决策可引用。写前查同层 CONTEXT 与相关 ADR；同结论复用，冲突先确认处置。涉及新技术决策的当前段推进前，须完成 ADR 落盘、CONTEXT 登记与正文引用，清除 `ADR-待定`。
