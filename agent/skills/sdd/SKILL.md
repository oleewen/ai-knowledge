---
name: sdd
description: >
  明确调用 SDD、要求规格驱动开发、指定 ToSpec、Spec Kit、OpenSpec 或自定义规格流程、接续已有规格任务时启动。
  支持 @sdd @grilling。普通复杂需求仅建议，单独点名其他技能、普通编程、只写 SDX 文档或讨论 SDD 时不接管。
---

# SDD

## 边界

| 负责 | 不负责 |
| --- | --- |
| 主 Agent 持有主对话，点名阶段必经，无更远目标时交接即停 | 代替用户决定取舍或越过宿主限制、用户授权与工程硬门禁 |

## 最短路径

启动时同批核实[全局门禁](references/gates.md)和[工作流](references/workflow.md)，由工作流定位当前阶段。仅维护或审计时查[参考索引](references/README.md)，异常时查[排障](references/gotchas.md)。

## 最少输入 / 风险约束

按[门禁](references/gates.md)核对项目位置、目标、终点和禁令。风险升级时补齐必检。

## 产出

按[完整交付](references/workflow.md#完整交付)或约定停点交回版本、证据与未验范围。

## 评测 / 脚本

按需查[本地工具](references/commands.md)。运行时不加载研发测试与评测。
