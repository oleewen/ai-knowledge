---
name: docs-agent
description: >
  维护仓库根 README.md 与 AGENTS.md，并按已落盘 INDEX-GUIDE.md 对齐入口信息。
  触发：/docs-agent、写 README/AGENTS、根入口与索引不同步。
  分流：INDEX 重建 → docs-indexing；实体 → docs-build；术语/事实 → docs-revise；SDD → sdx-*。
  约束：参数向导；写前意图澄清；单文件当前单元；写前 C + 写后烤干后 C/M/G/S/F。
---

# docs-agent

按已落盘 Index 对齐仓库根人类入口与 Agent 契约，一次只处理一个文件。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 根 `README.md` / `AGENTS.md`；`output`/`mode`；按落盘 Index 对齐 | 重写 `INDEX-GUIDE.md`（→ docs-indexing） |
| 三文件去重；`update` 合并有效正文 | `index.md`、knowledge 实体（→ docs-build） |
| 写后校验 `validate-guide.sh` | 术语链（→ docs-revise）；SDD/overview 主流程（→ sdx-* / 对应 docs） |

## 最短路径

1. [gates.md](references/gates.md) — 单元、写前追加字段、停点
2. [workflow.md](references/workflow.md) — 主线与校验
3. [execution-spec.md](references/execution-spec.md) · [three-file-spec.md](references/three-file-spec.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`output` ∈ `readme|agents|both`（默认 `both`）；`mode` ∈ `create|update`（默认 `update`）。`both` 默认 README → AGENTS，前者未收敛不推进后者。仅消费已落盘 Index；缺失 → 停转 `/docs-indexing`。写入策略与覆盖边界不清时先给选项。

## 产出

目标仓根 `README.md` / `AGENTS.md`（按 `output`）。骨架：[readme-skeleton](assets/readme-skeleton.md)、[agents-skeleton](assets/agents-skeleton.md)。

```bash
bash "$SKILL_DIR/scripts/validate-guide.sh" --root <repo> --output readme
```

## 评测 / 脚本

运行时：`scripts/validate-guide.sh`。维护：聚合 `--suite docs-agent`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)；跑法 [evaluation.md](references/evaluation.md)。
