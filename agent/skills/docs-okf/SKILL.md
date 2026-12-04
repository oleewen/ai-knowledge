---
name: docs-okf
description: >
  为已有 OKF bundle 注入治理 frontmatter，并校验结构、身份、关系、引用与联邦范围。
  触发：/docs-okf、OKF refresh、validate-okf。
  分流：九章 INDEX-GUIDE → docs-indexing；实体提取及第四章视角导航 → docs-build。
  约束：须目标仓 `.docsconfig`；轻流程自有 workflow；无单元循环/grilling；配置无效即停。
---

# docs-okf

维护已有 OKF bundle。先确定目标工程、模式及可选 bundle；已有明确输入直接使用。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `refresh` / `validate` / `dry-run`；治理 frontmatter、bundle 结构与关系、本地引用、联邦范围 | 九章 INDEX-GUIDE（→ docs-indexing） |
| 按 `.docsconfig` 定位 bundle 与脚本树 | 实体提取与第四章导航（→ docs-build） |
| knowledge-links `${WORK_SPACE}` 契约核对 | 目录 `index.md`、`viz.html`；猜路径或回退仓库内 `agent/` |

## 最短路径

1. [gates.md](references/gates.md) — 配置硬门禁、失败停点
2. [workflow.md](references/workflow.md) — 模式步骤与命令
3. [path-resolution.md](references/path-resolution.md) · [scripts.md](references/scripts.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标工程、模式（`refresh`/`validate`/`dry-run`）、可选 bundle。配置无效或缺键即停。`KNOWLEDGE_TYPE=meta` 须显式 `--bundle` 与 `--layer`。交付摘要前过 [受众 A/B](../../protocols/quality/audience.md#轻流程-ab含-okf)。

## 产出

治理 frontmatter 写入结果、统一校验诊断与未核实范围。不再生成、刷新或校验 `index.md` 与 `viz.html`。脚本走 `{DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/`。

```bash
bash "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/okf-indexing.sh" --bundle docs/archive --dry-run
```

## 评测 / 脚本

运行时：`scripts/okf-indexing.sh`、`okf-validate.sh`、`validate_bundle.py`。维护：聚合 `--suite docs-okf`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
