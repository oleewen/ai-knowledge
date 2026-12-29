---
name: kb-upgrade
description: >
  将已有知识库对齐到选定发布点，保护正文和联邦身份，验收后才更新基线。
  触发：/kb-upgrade、升级知识库、选择发布点、全量或增量对齐。
  分流：首次初始化 → kb-install；分级重置 → kb-reset；发布元库 → kb-publish。
  约束：默认可预览；基线不明禁止增量；每次核对模型兼容性；轻流程 C/M/S/F。
---

# kb-upgrade

按来源、日期版本和完整提交选定发布点，对齐消费库。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 列出并选择发布点，全量或增量对齐 | 首次初始化（→ kb-install） |
| 保护正文与联邦身份，验收后更新基线 | 分级重置（→ kb-reset） |
| 同日发布点按流水区分 | 发布四层元库（→ kb-publish） |

## 最短路径

1. [gates.md](references/gates.md) — 发布点、模式与验收
2. [workflow.md](references/workflow.md) — 选点、对齐与验收
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须提供消费库、来源、版本和模式。同日按流水选版。旧库须核实原来源及完整提交，基线不明停止，见[授权与停点](references/gates.md)。

旧批次命令 `docs-upgrade.sh` 仅供预览和列版本。升级写入统一由本技能的 `scripts/upgrade.py` 执行。使用本技能生成的预览摘要核准应用，外改后重新预览，验收通过才推进基线。

## 产出

模板差异与模型分流计划。验收后仅推进核准的基线。脚本：`scripts/upgrade.py`。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
