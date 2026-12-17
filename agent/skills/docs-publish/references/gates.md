# docs-publish 推进协议（binding）

绑定 [产出闸门](../../../modules/core/collaboration/contracts/gates.md) 与项目 [Git 提交前确认](../../../modules/core/engineering/contracts/git.md)。轻流程：预览确认后实跑；无语义族 `G` 环。误用分流见 [anti-patterns.md](anti-patterns.md)。

## 写前 / 预览

- 默认先预览。写入版本、提交、rebase、推送、快进合并、切换下一分支均为外部或不可逆 Git 操作 → 须 dry-run 结果明确且获用户确认后执行。
- 预览不改文件、不提交、不推送。
- 预览须可核对：当前分支、主分支识别、四层旧/新版本、白名单外改动、是否列出根级或层内 `TODO-LIST.md`、后续 Git 操作计划。
- 同版本重发须核对：当前分支恰为 `feature-yyyy.MM.dd`；`main` 上次发布到 HEAD 存在已提交的 tracked 非四层 `DESIGN.md` 变化；无变化即停。

## 授权与 plan-id

- 已有明确授权覆盖**同一具体计划**则沿用；否则取得确认后再 `--publish --expect-plan <plan-id>`。
- `plan-id` 只验证计划一致性，**不代替**用户授权。笼统「发布」请求不自动覆盖尚未展示的文件、版本与 Git 操作。
- 确认失效：版本字段变化、工作树范围变化、分支变化、远端状态变化、预览失败后重跑。
- `plan-id` 绑定：分支/HEAD、主分支与远端跟踪提交、origin 读写地址、目标版本、四层内容、TODO 范围、暂存/未暂存差异。不绑定 FETCH_HEAD、index mtime 等易变元数据。

## 范围白名单

- 允许发布的文件**只有**四个 `DESIGN.md`。
- 根级或四层内 `TODO-LIST.md` 仅当本次 dry-run 列出并经确认才可随发。
- 同版本重发在其他文件变化已提交时允许空 `docs-publish` 提交；空提交不豁免“其他文件必须有变化”的前置门禁。

## 失败边界

- 认证失败、分支保护、冲突、非快进或其他异常 → 立即停住并保留现场。
- 禁止默认动作：自动重试、回滚、强推、改写无关文件、冲突自动解决。
- rebase 退出零仍须检查未合并索引（autostash 恢复可能冲突）；有冲突保留 stash/现场并停止。

## 写后校核（完成宣称门槛）

须核对：发布提交 subject、四层版本一致、主分支快进到该提交、当前分支为新版本 feature 或同版本复用分支。任一项无法核实 → 只报告已完成阶段与阻塞点，**不**宣称发布完成。
