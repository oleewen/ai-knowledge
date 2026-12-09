# docs-publish 工作流

主线与脚本调用 SSOT。授权停点见 [gates.md](gates.md)；版本算法见 [versioning.md](versioning.md)。

一次发布只处理当前 Git 工作树与本次 dry-run 列出的文件。

## 主线

1. **预览** → 2. **授权**（gates）→ 3. **执行** → 4. **完成校核**（gates）

## 脚本调用

在目标仓库工作树：

```bash
# 预览：不改文件、不提交、不联网写入
bash agent/skills/docs-publish/scripts/docs-publish.sh --dry-run

# 确认同一预览后正式发布
bash agent/skills/docs-publish/scripts/docs-publish.sh --publish --expect-plan <预览的plan-id>
```

## 1. 预览

运行 `--dry-run`。核对项见 [gates 写前](gates.md#写前--预览)。本阶段零写入。

同版本重发预览还须核对：

1. 当前分支恰为 `feature-yyyy.MM.dd`。
2. `main` 最近发布提交到 HEAD 间存在已提交的 tracked 非四层 `DESIGN.md` 文件变化。
3. 变化只取当前分支已提交内容；未提交非白名单文件仍硬停。

## 2. 授权

按 [gates 授权](gates.md#授权与-plan-id) 取得或沿用覆盖本计划的确认后，方可 `--publish --expect-plan`。

## 3. 执行

脚本顺序：

1. fetch 前核对 plan-id；获取远端主分支后再核。内容/暂存/日期/Git 基线变化 → 停，重新预览。
2. rebase 当前 feature；即使退出零也查未合并索引。有冲突保留现场并停。核对分支/工作区/版本基线未变后，更新四层版本并暂存允许文件。
3. 再独立核暂存区白名单，创建固定 subject 的 `docs-publish` 提交（见 [发布标记](versioning.md#发布标记)）。同版本重发在其他文件变化已提交时允许空发布提交，正文列出这些变化文件。
4. 推送当前 feature。
5. 快进合并到主分支并推送主分支。
6. 新版本创建并切换下一 `feature-yyyy.MM.dd`；同版本重发复用当前同名分支，不另建分支。

任一步失败 → [失败边界](gates.md#失败边界)。

## 4. 完成校核

按 [gates 写后](gates.md#写后校核完成宣称门槛) 核对；无法核实则不宣称完成。

**本体派生（warn-only）**：完成校核后唤起 `/docs-ontology generate` 重建 TBox；失败只报告告警，不阻断发布完成。
