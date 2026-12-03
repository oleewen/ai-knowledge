# docs-publish 排障

症状 → 处置。分流误用见 [anti-patterns.md](anti-patterns.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 在主分支或 detached HEAD 上运行 | 停止；切到发布用 feature 后重新 dry-run |
| 四层版本缺失、非法或不一致 | 停止；修复字段后重新预览，不手工猜版本 |
| 当天规范版本已是 `yyyy.MM.dd` | 停止；同日不可再发，次日再 dry-run |
| 下一 `feature-yyyy.MM.dd` 已存在 | 停止；处理重名分支后重新预览 |
| 存在白名单外暂存或未暂存改动 | 停止；勿把无关文件并入发布提交 |
| plan-id 缺失或失配 | 重新预览并核对授权；不能直接换新标识绕过确认 |
| autostash 恢复产生未合并索引 | 保留冲突与 stash；即使 rebase 返回零也不能继续暂存/发布 |
| 根级或层内 `TODO-LIST.md` 未在预览中纳入 | 不加入发布范围；先重新 dry-run 收口 |
| fetch / rebase / 认证 / 分支保护 / push 失败 | 保留现场并报告失败阶段；不自动重试、回滚或强推 |
| 预览后工作树、分支或远端状态变化 | 原确认失效；重新 dry-run 并重新确认 |
