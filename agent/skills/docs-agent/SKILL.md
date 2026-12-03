---
name: docs-agent
description: >
  维护仓库根 README.md 与 AGENTS.md，并按已落盘 INDEX-GUIDE.md 对齐入口信息。
  触发：/docs-agent、写 README/AGENTS、根入口与索引不同步。
  分流：INDEX 重建 → docs-indexing；实体 → docs-build；术语/事实 → docs-revise；SDD → sdx-*。
  约束：只消费已落盘 Index；单文件当前单元；写前 C + 写后烤干。
---

# docs-agent

维护仓库根 `README.md` 与 `AGENTS.md`。入口只留职责、约束与下钻路径。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 根 `README.md`、`AGENTS.md`；`output`/`mode`；按已落盘 Index 对齐 | 重写 `INDEX-GUIDE.md`、`index.md`、knowledge 实体、术语链、SDD/overview 主流程 |

## 最短路径

1. [gates.md](references/gates.md) — 单元、写前追加字段、停点
2. [workflow.md](references/workflow.md) — 主线与校验脚本
3. [execution-spec.md](references/execution-spec.md) · [three-file-spec.md](references/three-file-spec.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`output` ∈ `readme|agents|both`；`mode` ∈ `create|update`。`both` 默认 README 后 AGENTS，前者未收敛不推进后者。仅消费已落盘 Index；缺失 → 停转 `/docs-indexing`。`update` 合并已有正文；覆盖边界不清时先给选项。

## 产出

目标仓根 `README.md` / `AGENTS.md`（按 `output`）。骨架：[readme-skeleton](assets/readme-skeleton.md)、[agents-skeleton](assets/agents-skeleton.md)。

```bash
bash "$SKILL_DIR/scripts/validate-guide.sh" --root <repo> --output readme
```

## 评测 / 脚本

运行时：`scripts/validate-guide.sh`。维护：`bash tests/test-validate-guide.sh`；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../references/skill-skeleton.md)。
