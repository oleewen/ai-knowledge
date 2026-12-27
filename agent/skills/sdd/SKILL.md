---
name: sdd
description: >
  协调 Spec Driven Development（SDD、规格驱动开发），选择 ToSpec、Spec Kit、OpenSpec 或用户自定义流程。
  用于按指定框架推进、选择简单/轻量/复杂模式、从现有阶段继续，或组合调用 @sdd @grilling。
  单独点名阶段技能、普通编程或只写 SDX 文档时不自动接管。
---

# SDD

按项目和授权范围协调规格驱动开发，只加载当前框架和阶段所需材料。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 选择框架、核实能力、按约定停点交接 | 替用户决定业务取舍或扩大授权 |
| ToSpec 的工单调度与验收 | 接管单独调用的阶段技能，或给其他框架套用 ToSpec 规则 |

## 最短路径

1. 读[授权与停点](references/gates.md)，确认本次可执行范围。
2. 按[工作流](references/workflow.md)选择框架和模式（ToSpec 支持简单、轻量、复杂）。多套可用且未指定时等待用户选择。
3. 从[参考索引](references/README.md)加载对应阶段。遇阻查[排障](references/gotchas.md)。

## 最少输入 / 风险约束

提供目标和项目位置，可指定框架、模式和阶段。`@sdd @grilling` 只按 ToSpec 预设追问，优先使用已安装的仓内新版，确认后交接即停。

ToSpec 仅获发布批准时发布即停。明确要求实施后，默认允许本地提交，委派时可隔离并行、串行合入本地集成分支，验收通过后由 sdd 汇总本地收尾操作，有待办时统一确认，详见[授权与停点](references/gates.md)。

## 产出

按约定阶段交付结果和验证依据。ToSpec 建票时使用的默认活动目录为 `.sdd/spec-<slug>/`。其他框架沿用其约定。

## 评测 / 脚本

运行入口见[本地工具](references/commands.md)。仓库内的路由样本和验收清单仅供开发验证。
