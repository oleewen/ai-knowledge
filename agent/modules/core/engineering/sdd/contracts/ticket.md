# SDD 工单与依赖

每票保存为活动 Feature 下的 `issues/<id>-<slug>.md`。从[模板](../templates/ticket.md)复制后替换示例内容。编号是文件名第一段的非空字符串，保留前导零，Feature 内唯一。新增前置票分配新号，只调整依赖方的引用。例如给 02 添加 05 时写 `blocked_by: ["05"]`，原有下游仍引用 02。

YAML 头以独占行的 `---` 开闭，字段不得重复。必填 id、type、status 和字符串列表 blocked_by。type 只允许 task 或 verification。引用可用本地编号或同一 Feature 的 `feature-demo#02`。父规格和外部议题只作关联，放在工单目录外。正文保留一级标题和非空二级章节 Outcome、Acceptance Criteria。约束、协调、验证、决定与执行记录按需补充。

## 状态与就绪

唯一生命周期字段 status 按 pending → claimed → implemented → resolved 推进。claimed 或 implemented 遇实际障碍可转 blocked，头部必须写非空字符串 reason 和 unblock_when。障碍解除、安全释放或有理由重开已验收票后回 pending。重开须记录原因。写入方应拒绝非法迁移并保留原件。

正常等待保持 pending。只有所有直接前置均为 resolved 的 pending 票才进入 ready。标签和复选框不参与计算。必要决定和共享契约应显式建为前置票，未编码的业务条件由编排者在认领前核实。委派时仅编排者维护状态。

## 只读检查

check 和 status 共享一次全图检查。无工单时集合为空。重复编号报告双方文件，缺失引用报告依赖方与目标，循环报告一条闭合路径。任一错误使 ready 和 waiting 为空，禁止按部分图调度。检查只覆盖当前快照，无法证明历史迁移或业务验收有效。
