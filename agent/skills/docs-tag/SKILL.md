---
name: docs-tag
description: >
  为四层知识库 overview 扫描候选关键词、维护关键词/忽略词附录、标记相关表行并刷新架构摘录。
  触发：/docs-tag、给概览打标签、关键词相关度扫描、候选分流 keywords/ignores、phase 3/excerpt 刷新。
  分流：第三列知识提炼 → docs-extract；全文术语修订 → docs-revise；索引重建 → docs-indexing。
  约束：轻流程 C/M/S/F；单 overview 当前单元；候选须用户选词，不代选。
---

# docs-tag

处理单个 `{DOC_DIR}/knowledge/overview/{NAME}-overview.md`；只跑用户选定阶段。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `1-scan` / `1-write` / `2` / `3`/`excerpt`；附录 keywords/ignores；表行 ✅；架构摘录 | overview 第三列提炼（→ docs-extract） |
| 候选展示与用户分流为 keywords 或 ignores | 全文术语链修订（→ docs-revise）；知识索引（→ docs-indexing） |
| 引用边界核对（脚本不替代） | Agent 调用交互入口 `--phase 1` / `all`；未经选词写入 |

## 最短路径

1. [gates.md](references/gates.md) — 授权、停顿、轻流程动作
2. [workflow.md](references/workflow.md) — 参数与分阶段命令
3. 候选质量 → [algorithm.md](references/algorithm.md)；异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)
4. 验收 → [evaluation.md](references/evaluation.md)

## 最少输入 / 风险约束

收口 `--file`、阶段及该阶段参数；复述解析路径与默认值。`1-write` 须有用户 `--selected` 和/或 `--ignored`。`all` 授权本文件分步衔接，不授权代选词或扩到其他 overview。写入前核 [knowledge 引用边界](../../modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界)。

## 产出

目标 overview：附录 YAML、副标题列 ✅、架构摘录表（按阶段）。脚本：

```bash
python3 agent/skills/docs-tag/scripts/keyword_tag.py --help
```

安装环境按当前技能目录定位脚本，不假设安装目录仍叫 `agent/`。

## 评测 / 脚本

运行时：`scripts/keyword_tag.py`（仅 Python 3 标准库）。维护：聚合 `--suite docs-tag`（需 pytest、hypothesis、PyYAML）。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)；跑法 [evaluation.md](references/evaluation.md)。
