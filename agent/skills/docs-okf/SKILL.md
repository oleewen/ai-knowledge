---
name: docs-okf
description: >
  刷新 OKF bundle 的目录 index.md、生成 viz.html 并校验产物。
  触发：/docs-okf、OKF refresh、validate-okf 或 OKF 可视化更新。
  分流：九章 INDEX-GUIDE → docs-indexing；实体提取及第四章视角导航 → docs-build。
  约束：须目标仓 `.docsconfig`；轻流程自有 workflow；无单元循环/grilling；配置无效即停。
---

# docs-okf

维护已有 OKF bundle。先确定目标工程、模式及可选 bundle；已有明确输入直接使用。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `refresh` / `validate` / `viz` / `dry-run`；目录 index、viz、产物校验 | 九章 INDEX-GUIDE（→ docs-indexing） |
| 按 `.docsconfig` 定位 bundle 与脚本树 | 实体提取与第四章导航（→ docs-build） |
| knowledge-links `${WORK_SPACE}` 契约核对 | 猜路径、回退仓库内 `agent/`；ERROR 降为 WARN 后继续 |

## 最短路径

1. [gates.md](references/gates.md) — 配置硬门禁、失败停点
2. [workflow.md](references/workflow.md) — 模式步骤与命令
3. [path-resolution.md](references/path-resolution.md) · [scripts.md](references/scripts.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标工程、模式（`refresh`/`validate`/`viz`/`dry-run`）、可选 bundle。配置无效或缺键即停。`KNOWLEDGE_TYPE=meta` 须显式 `--bundle` 与 `--layer`。交付摘要前过 [受众 A/B](../../references/audience-and-language.md#轻流程-ab含-okf)。

## 产出

目标 bundle 内 `index.md`（OKF 标记块）、`viz.html` 及校验报告（按模式）。脚本走 `{DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/`。

```bash
bash "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/okf-indexing.sh" --bundle docs/archive --dry-run
```

## 评测 / 脚本

运行时：`scripts/okf-indexing.sh`、`okf-validate.sh`、`visualize.py` 等。维护：聚合 `--suite docs-okf`；浏览器显式 `--suite docs-okf-browser`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
