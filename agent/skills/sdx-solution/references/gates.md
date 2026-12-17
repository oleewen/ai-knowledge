# sdx-solution 推进协议（binding）

绑定 [写前意图澄清](../../../modules/core/collaboration/contracts/clarify.md)、[单元推进](../../../modules/core/collaboration/contracts/unit-cycle.md) 与 [写后烤干](../../../modules/core/collaboration/contracts/grilling.md)。动作 `C/M/G/F`（无 `S`）及重开规则只在共享文件维护。生成遵循 [精简原则](../../../modules/core/writing/contracts/simplify.md)。误用见 [anti-patterns.md](anti-patterns.md)。流程见 [workflow.md](workflow.md)。

## 当前段

模板中的一段。默认一次一段；批确认与重开按共享协议。

## 写入约束

- 七章标题与顺序以 [模板](../assets/solution-template.md) 为准；每版完整可读；版本、parent 与正文承接一致
- 原始业务材料可起步；事实须有已读来源，拟议用业务描述，缺证据标待核实。缺口仅阻塞依赖该事实的结论；不创建知识实体或虚构 ID
- 交付包切分、影响服务改动、主数据主权、技术约束与例外融入 §2–§5；数据使用者 ≠ 权威维护者
- 产品职责优先；仅已确认依据可写已知系统对应；不推演系统承接；不写系统 FR/MVP 或接口/库表详设。§6 = 方案级里程碑、验收与退出条件
- 业务取舍放 §5.2；持久技术决策按 [SDX-ADR](../../../modules/sdx/decision/contracts/lifecycle.md)；未读公司基准不得声称无技术例外
- 旧六段续写前展示映射、缺口与保留范围，确认后升级；仅续写授权 ≠ 迁移授权。校验只读识别旧稿，不自动改写
- 版本链与草稿续写遵循 [core-concepts.md](core-concepts.md#多份与现行)

## 必须停下

| 情况 | 处理 |
| --- | --- |
| `KNOWLEDGE_TYPE` 非 `solution`/`sln` | 硬停 |
| 新建时前驱已有后继；续写目标已有后继或未明确为当前草稿 | 硬停 |
| 要把未核实实体/关系写成事实，或拟议伪装成已存在实体 | 停该结论；列缺口 |
| 目标文件已存在且本次非续写；或链上重复 ID / 悬空 parent / 分叉 / 自指 / 环 | 硬停 |
| 技术基准未读、关系缺失或前文前提变化 | 先收口问题；不能把未知写成「无例外」 |

## 写后

每段默认必须烤干，表见 [workflow.md](workflow.md#写后默认表)。核实本段实体与关系、跨段范围、前驱增量及 [质量清单受众要点](quality-checklist.md)。
