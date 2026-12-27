# SKILL 正文骨架 SSOT

> **定位**：所有仓内技能对齐 `SKILL.md` 正文形状的唯一真源。目录树契约见 [tree.md](tree.md)；能力路由见 [skills/routing.md](../../../../../skills/routing.md)。
> 改通用模板须同步各技能 diff；族差异只改下文对应节。

**最后更新**: 2026-12-27

## Markdown 骨架（≤55 行）

行数含元数据和空行。入口只有一个 H1，以下四个必选二级标题按顺序出现。仅「评测 / 脚本」可省略。边界表列出职责与排除项。最短路径链接门禁和工作流，风险段就近链接门禁。阶段交接放在产出中，示例与操作细节放入工作流。

```markdown
---
name: <skill>
description: >
  <第三人称能力句>。
  触发：<`/slash` 与口述同义>。
  分流：<相邻技能一句>。
  推进协议或约束：<见下方族差异>。
---

# <title>（一行定位）

## 边界

| 负责 | 不负责 |
|------|--------|
| … | … |

## 最短路径

1. [gates.md](references/gates.md)
2. [workflow.md](references/workflow.md)
3. …（按需链接排障或参考索引）

## 最少输入 / 风险约束

（1–3 句说明必需输入和风险，见[授权与停点](references/gates.md)）

## 产出

（对话结果、文件路径或交接依据）

## 评测 / 脚本

（各 1–2 行指针。源码专用路径用行内代码标明，无则删节）
```

## description 规范（共通）

1. **第三人称**、动词开头；含触发、分流、推进协议或真实约束；≤1024 字符。
2. **不与**正文「边界」表逐字重复。
3. 协议措辞按下方 **docs / sdx 差异**；可再补本技能真实硬约束（如 `.docsconfig`、仅 `company`）。

## 禁止出现在 SKILL.md（共通）

- 与「最短路径」重复的「执行顺序 N 步」长表
- 「五步索引」等与 `workflow.md` 双表（workflow 为 SSOT）
- 与 `gates.md` / `workflow.md` 重复的参数长表（参数 SSOT → workflow 或 core-concepts）
- 「参考索引」全表（`references/README.md` 为 SSOT）

## references 共通分工

| 文件 | SSOT |
| ---- | ---- |
| `gates.md` | 写前/写后停点、授权、失败边界；绑定共享协议不复制全文 |
| `workflow.md` | 主线步骤、当前单元、参数与脚本 invocation |
| `gotchas.md` | 症状 → 检查与处置（见 [tree.md](tree.md)） |
| `anti-patterns.md` | 误用 → 正确落点（建议 ≥3） |
| `references/README.md` | 索引表（何时读） |

---

## 按能力填写

| 能力 | 入口需要说明 |
| --- | --- |
| 只读分析或追问 | 最少材料、澄清结束条件和交付结论。共识不授予写入权。 |
| 流程协调 | 选择依据、受托范围、交接和停止条件。分支细则按需读取。 |
| 工具操作 | 作用对象、预览与执行的区别、写入授权和可核验结果。 |

按实际能力组合要求，不为套用模板添加参数、脚本或额外确认。下列族专属协议仅适用于对应技能。

## docs 族差异

| 项 | 要求 |
| --- | --- |
| description 协议句 | 「参数向导 / 当前单元 / 轻量校核」或 `.docsconfig` 等真实硬约束；轻流程技能写轻流程动作，不强制意图澄清全文 |
| 可选 references | `brainstorming-integration.md`（≤20 行 + 链 gates）；按需 `quality-checklist` / `core-concepts` |
| 受众 / 设计原则 | 不建技能内 audience 或 design-principles 副本；受众并入 checklist 或外链 [modules/core/writing/contracts/audience.md](../../../writing/contracts/audience.md) |

## sdx 族差异

| 项 | 要求 |
| --- | --- |
| description 协议句 | 参数向导；写前意图澄清；当前单元；写后烤干；动作 **C/M/G/F（无 S）** |
| 额外禁止 | 在 SKILL 复制 SOLUTION 七章、IDEA-ID、里程碑或 ADR 落盘全文 |
| 建议 references | `quality-checklist.md`（含受众要点）；`core-concepts.md`（身份/关系；可并入原 design-principles） |
| 共享协议 | 只链 [intent-clarify](../../../collaboration/contracts/clarify.md)、[unit-cycle-protocol](../../../collaboration/contracts/unit-cycle.md)、[grilling-skill](../../../collaboration/contracts/grilling.md)、[simplify-principles](../../../writing/contracts/simplify.md) |

旧名 `docs-skill-skeleton.md` / `sdx-skill-skeleton.md` 已并入本文；勿再新增副本。
