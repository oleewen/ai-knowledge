---
name: sdd
description: >
  协调 Spec Driven Development（SDD、规格驱动开发），选择 ToSpec、Spec Kit、OpenSpec 或用户自定义流程。
  用于按指定框架推进、选择轻量/简单/复杂模式、从现有阶段继续，或组合 @sdd 与 $grilling 等原生技能。
  单独点名原生技能、普通编程或只写 SDX 文档时不自动接管。
---

# SDD

先确定当前项目、目标与授权范围。先读后写。只加载所选框架与当前阶段需要的材料。

## 确定框架和停点

1. 识别当前请求中的框架、模式、阶段和停止条件。沿用同一任务已经明确的选择。接受客户端选中的技能，也接受正文中的 `@sdd` 或 `$sdd`。引用旧记录、示例、代码块中的命令不代表用户在调用。
2. 用户明确选定一个框架时只用该框架。仅列举多个候选不算选定。点名本技能并明确点名下表中一个原生技能，默认已选择 **ToSpec 的该阶段**。例如 `@sdd $grilling` 只做带预设的追问，确认后交接即停。若另指框架，先按该框架核对阶段映射。多个阶段按明确范围执行，顺序或终点不清先问。
3. 未选择时按[框架发现与自定义](references/frameworks.md)只读检查。**多套可用时列出候选及依据，询问用户选哪一套并等待**。只有一套时说明选择。没有可用能力或发现未完成的其他框架工作时说明缺项，禁止静默替换、混写或初始化。外部和自定义框架按其原生流程执行，到约定停点即返回。
4. 执行前读[通用调用约束](references/invocation.md)。ToSpec 按下表加载当前阶段预设，涉及工单时查[本地工具](references/commands.md)。

## ToSpec 路径

| 模式 | 适用与最短路径 |
| --- | --- |
| 轻量 | 已明确的局部修复或非行为改动。直接 implement，按风险验证和审查。不生成规格、工单或工作区记录。 |
| 简单 | 一个可独立验收的目标。按需 grilling → to-spec → to-tickets，批准后发布一张票。获实施授权后 implement 使用 single-claim 和 single-update，工具负责互斥。 |
| 复杂 | 多票、依赖图或独立集成验收。按需 grilling → to-spec → to-tickets，获批并获实施授权后 implement-spec 提出委派顺序，协调者调度 implement，串行接收、集成和联合验收。 |

明确模式优先。未指定时按现有工单图与目标选最短可行路径，说明依据。已有明确材料可跳过追问或规格，已发布的票不再拆。不可把多票当无票任务绕过认领。模式与现场冲突时说明差异并请用户选择。简单或轻量也可能高风险。TDD 在实施中逐行为运行，审查在候选版本上进行。工程要求更严时从严。

## ToSpec 阶段预设

- [grilling](references/tospec/grilling.md)
- [to-spec](references/tospec/to-spec.md)
- [to-tickets](references/tospec/to-tickets.md)
- [implement-spec](references/tospec/implement-spec.md)
- [implement](references/tospec/implement.md)
- [tdd](references/tospec/tdd.md)
- [code-review](references/tospec/code-review.md)
