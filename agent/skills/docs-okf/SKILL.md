---
name: docs-okf
description: >
  为已有 OKF bundle 注入治理 frontmatter，执行本地与官方校验，并构建 SQLite 全文/实体/关系索引与查询入口。
  触发：/docs-okf、OKF refresh、validate-okf、build/search/entity/neighbors/path/stats。
  分流：知识索引指南（`INDEX-GUIDE.md`）→ docs-indexing；实体提取与实体导航 → docs-build。
  约束：须目标仓 `.docsconfig`；knowledge 默认 `{DOC_DIR}/knowledge`；meta 从 knowledge 末级目录推断逻辑层；轻流程自有 workflow。
---

# docs-okf

维护已有 OKF bundle，并提供可重建的文件级 SQLite 索引。先确定目标工程、模式及可选 `--knowledge`；已有明确输入直接使用。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `refresh` / `validate` / `build` / `search` / `entity` / `neighbors` / `path` / `stats` | 生成 OKF bundle、`index.md`、`log.md`、bundle 元数据或 `viz.html` |
| 治理 frontmatter、bundle 结构/身份/关系/本地引用/联邦范围 | 知识索引指南（`INDEX-GUIDE.md`）（→ docs-indexing） |
| SQLite 全文、实体图、trust-v2 与查询 | 实体提取与实体导航（→ docs-build） |
| 从 `.docsconfig` 解析 `DOC_DIR`；按 knowledge 末级目录推断 meta 逻辑层 | 猜测路径、回退仓库内 `agent/`、读取环境变量覆盖 |

`docs-okf/scripts/okf-index` 是内部索引入口，不注册独立 Skill；对用户只暴露 `docs-okf` 模式。

## 最短路径

1. [gates.md](references/gates.md) — 配置、写入和失败停点
2. [workflow.md](references/workflow.md) — refresh / validate / build / query 主线
3. [path-resolution.md](references/path-resolution.md) · [parameters.md](references/parameters.md) · [scripts.md](references/scripts.md)
4. [index-schema.md](references/index-schema.md) · [trust-score.md](references/trust-score.md) · [gotchas.md](references/gotchas.md) · [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

目标工程与模式。knowledge 默认读取 `{DOC_DIR}/knowledge`；只有显式需要时才传仓库相对的 `--knowledge`。不支持 `BUNDLE`、`DOCS_DIR` 等环境变量覆盖。`KNOWLEDGE_TYPE=meta` 不要求 `--layer`；knowledge 末级目录必须是 `application`、`system`、`solution` 或 `company`，此时必须显式传 `--knowledge`。`refresh` 不自动构建索引。

## 产出

- `refresh`：治理 frontmatter 写入结果与本地校验诊断。
- `validate`：本地统一校验 + 官方 OKF validator 结果。
- `build`：`{DOC_DIR}/.knowledge-index/knowledge.sqlite3` 与 `.gitignore`。
- 查询：稳定 JSON 或逐行文本，含实体、关系与 trust-v2。

## 命令映射

```bash
bash "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/okf-refresh.sh" --knowledge docs/knowledge
bash "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/okf-index" validate --knowledge docs/knowledge --json
python3 "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/okf-index" build --knowledge docs/knowledge
```

`okf-validate.sh` 是 refresh 使用的本地校验入口；直接执行 `okf-index validate` 时还会运行官方 validator。

## 评测 / 脚本

运行时：`scripts/okf-refresh.sh`、`okf-validate.sh`、`okf-index`、`okf_index/`、`validate_bundle.py`。聚合 `--suite docs-okf`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
