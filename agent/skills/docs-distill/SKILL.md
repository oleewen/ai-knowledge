---
name: docs-distill
description: >
  将已挂载联邦槽位的核实内容按目标层契约全量去重，写入 system、solution 或 company overview 第三列。
  触发：/docs-distill、槽位上行、同步应用/系统/解决方案到上层 overview。
  分流：非槽位资料 → docs-extract；overview 归档 → docs-archive；索引 → docs-indexing。
  约束：参数向导；写前意图澄清与事实冲突门禁；须挂载非空槽位；单 overview 当前单元；全量模式；写前 C（明确 dry-run 可直预览）+ 写后烤干后 C/M/G/S/F。
---

# docs-distill

把一个已挂载、内容已核实的联邦槽位全量提炼到上层 `{NAME}-overview.md` 第三列。Agent 写正文；脚本只做参数、路径与前置校验。

## 边界

| 负责 | 不负责 |
| --- | --- |
| system/solution/company 边：槽位 → 对应层 overview 第三列全量 delta | 非槽位资料（→ docs-extract）；overview 归档（→ docs-archive） |
| 职责/粒度契约闭合；`--dry-run` 预览；引用边界核对 | `application` overview；`--since` / `DISTILL-LOG`；索引重建 |
| 新建时从模板替换 `{NAME}` | 脚本生成正文；从源仓直读绕过联邦挂载 |

`DOC_DIR` ≠ `KNOWLEDGE_TYPE`。边：system ← application；solution ← system；company ← solution。路径见 [workflow.md](references/workflow.md)。

## 最短路径

1. [gates.md](references/gates.md) — 单元、追加字段、原子性
2. [workflow.md](references/workflow.md) — 参数、步骤、脚本 I/O
3. [scope-clarity.md](references/scope-clarity.md) · [federation-spec.md](references/federation-spec.md) · [distill-spec.md](references/distill-spec.md)
4. 验收 → [quality-checklist.md](references/quality-checklist.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

收口 `DOC_DIR`、知识层、`--name`、写入或 `--dry-run`。契约缺失/模糊/冲突 → 硬停，结论先落盘。槽位异常先 [docs-link](../docs-link/SKILL.md)。正式写入须写前 `C`；明确 dry-run 且契约齐备可直预览。

## 产出

`{DOC_DIR}/knowledge/overview/{NAME}-overview.md` 第三列（或 dry-run 三分区）。不写 `DISTILL-LOG`。

```bash
bash "$SKILL_DIR/scripts/run-docs-distill.sh" \
  --root /path/to/repo --doc-dir docs --layer system --name billing-appeal --dry-run
```

## 评测 / 脚本

运行时：`scripts/run-docs-distill.sh`（仅前置校验；Bash 5+）。维护：聚合 `--suite docs-distill`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)；跑法 [evaluation.md](references/evaluation.md)。
