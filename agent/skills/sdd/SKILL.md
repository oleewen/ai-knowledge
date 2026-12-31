---
name: sdd
description: >
  明确调用 SDD、要求规格驱动开发、指定 ToSpec、Spec Kit、OpenSpec 或自定义规格流程、接续已有规格任务时启动。
  支持 @sdd @grilling。普通复杂需求仅建议，单独点名其他技能、普通编程、只写 SDX 文档或讨论 SDD 时不接管。
---

# SDD

识别目标 → 选用框架 → 需求澄清 → 设计实现 → 交付归档 → 复盘改进

## 边界

| 负责 | 不负责 |
| --- | --- |
| 主 Agent 持有主对话，点名阶段必经，无更远目标时交接即停 | 代替用户决定取舍或越过宿主限制、用户授权与工程硬门禁 |

## 最短路径

先读[授权与停点](references/gates.md)和[工作流](references/workflow.md)。从[索引](references/README.md)按需加载当前框架、阶段、能力和操作契约。已读且未变化的不重读。异常才查[写权恢复](references/contracts/execution-recovery.md)或[排障](references/gotchas.md)。

## 最少输入 / 风险约束

按[门禁](references/gates.md)核对项目位置、目标、终点和禁令。新任务按本次指定、项目默认、ToSpec 选择，接续沿用原框架。风险升级时补齐必检。

## 产出

按[完整交付](references/workflow.md#完整交付)或约定停点交回版本、证据与未验范围。

## 评测 / 脚本

按需查[本地工具](references/commands.md)。运行时不加载研发测试与评测。
