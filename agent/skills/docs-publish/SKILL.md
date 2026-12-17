---
name: docs-publish
description: >
  发布四层知识库版本：校验四层 DESIGN.md、计算 yyyy.MM.dd，支持同版本在存在其他文件变化时重发；
  先输出可审阅的 dry-run，获用户明确确认后再执行 commit、rebase、push、快进合并和分支收尾。
  触发：/docs-publish、四层版本发布。
  分流：模板对齐 → docs-upgrade；精简 → docs-simplify；只改版本字段非发布 → docs-revise；普通 Git → 项目约定。
  约束：默认 dry-run；plan-id 不代替授权；失败保留现场、不自动重试。
---

# docs-publish

统一更新 `application/`、`system/`、`solution/`、`company/` 下 `DESIGN.md` 的发布版本，并完成约定 Git 边界操作。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 四层 `DESIGN.md` 版本校验与 `yyyy.MM.dd` 发布；同版本重发门禁 | 文档正文升级（→ docs-upgrade） |
| dry-run 计划、授权后的 commit/rebase/push/快进/分支复用或新建 | 结构精简（→ docs-simplify）；术语/字段修订（→ docs-revise） |
| 可选随发已列入预览的 `TODO-LIST.md` | 一般分支推送或普通提交（按项目 Git 约定） |

## 最短路径

1. [gates.md](references/gates.md) — 授权、白名单、失败停点
2. [workflow.md](references/workflow.md) — 预览→执行→校核与脚本调用
3. [versioning.md](references/versioning.md) — 版本计算与提交标记
4. 阻塞 → [gotchas.md](references/gotchas.md)；分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

在目标仓 feature 分支工作树运行。默认先 `--dry-run`；写入版本与一切不可逆 Git 操作须确认覆盖**同一**预览计划。`plan-id` 只验计划一致性，不代替用户授权。暂存区/工作区/版本日期/Git 基线变化 → 重新预览。同版本重发只在当前分支为 `feature-yyyy.MM.dd`、且 `main` 上次发布到 HEAD 间存在已提交的非四层 `DESIGN.md` 文件变化时允许；该发布标记可为空提交。

## 产出

四层一致 `version`（可保持同值）、`docs-publish: version yyyy.MM.dd` 提交、主分支快进，以及下一版本 `feature-yyyy.MM.dd` 分支或同版本复用原分支。调用见 [workflow.md](references/workflow.md#脚本调用)。

## 评测 / 脚本

运行时：`scripts/docs-publish.sh`。维护：聚合 `--suite docs-publish`（`cases:`）。跑法 [evaluation.md](references/evaluation.md)；判分 [grader.md](agents/grader.md)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
