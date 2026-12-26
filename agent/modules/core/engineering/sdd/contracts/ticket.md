# SDD 工单与依赖

每票保存为活动 Feature 下的 `issues/<id>-<slug>.md`。从[模板](../templates/ticket.md)复制后替换示例内容。编号是文件名第一段的非空字符串，保留前导零，Feature 内唯一。新增前置票分配新号，只调整依赖方的引用。例如给 02 添加 05 时写 `blocked_by: ["05"]`，原有下游仍引用 02。

YAML 头以独占行的 `---` 开闭，字段不得重复。必填 id、type、status 和字符串列表 blocked_by。type 只允许 task 或 verification。引用可用本地编号或同一 Feature 的 `feature-demo#02`。父规格和外部议题只作关联，放在工单目录外。正文保留一级标题和非空二级章节 Outcome、Acceptance Criteria。约束、协调、验证、决定与执行记录按需补充。

## 状态与就绪

唯一生命周期字段 status 按 pending → claimed → implemented → resolved 推进。claimed 或 implemented 遇实际障碍可转 blocked，头部必须写非空字符串 reason 和 unblock_when。障碍解除、安全释放或有理由重开已验收票后回 pending。重开须记录原因。写入方应拒绝非法迁移并保留原件。

正常等待保持 pending。只有所有直接前置均为 resolved 的 pending 票才进入 ready。标签和复选框不参与计算。必要决定和共享契约应显式建为前置票，未编码的业务条件由编排者在认领前核实。委派时仅编排者维护状态。

## 需求变化与重开

保留初始 Spec。在当前票正文 Decisions 记录决定来源、影响范围和新要求，同步更新 Outcome、Acceptance Criteria 和约束。已有决定的遗漏直接补票。新增业务取舍只暂停受影响工作，写明待用户裁定的问题和解除条件。独立能力另开票，缺陷重开责任票或关联修复票。

认领时把[单票需求摘要](acceptance.md)写入签名保护的 claim.requirements_digest。摘要包含规格、计划、本票和全部直接与间接前置的类型、依赖、重开标识及 Evidence 外正文，忽略验收勾选、状态、认领和证据。进入 implemented 或 resolved 前重新计算并检查前置验收。旧认领缺摘要或不匹配时，保留现场，评估后安全释放并重新认领。文件版本检查仍须通过。旧版有依赖的票须核对新摘要后再使用证据。

通过 update 把 resolved 退回 pending 时写明原因，工具生成新的 reopen_id。按依赖顺序核实所有下游，未确定前保留历史状态但禁止采用旧结论。unmet_dependencies 列出各票未通过的直接前置。对已有结果，在下游 YAML 头写 impact，包含 action、非空字符串 reason 和 requirements（当前单票摘要）。理由列出相关上游编号、变化与判断依据。

- rework 表示实现须改。重开责任票并说明理由，重新认领、实施和验收。新认领绑定当前上游，无须重复评估相同变化。
- reverify 表示只需复验。保留完成状态，重跑受影响检查并更新 Evidence 的输入、实际结果、版本和摘要。
- unaffected 表示确认无影响。保留完成状态和原实测记录，核实等效性后更新 Evidence 的 requirements。

统一报告同时绑定影响判断和逐票证据。仅改摘要不能证明已复验，负责人须核实原始结果。例如从超过改为达到 24 小时，应验证 23:59:59 不通知，24:00:00 通知一次，重复检查不再通知。

## 只读检查

check 和 status 共享一次全图检查。无工单时集合为空。重复编号报告双方文件，缺失引用报告依赖方与目标，循环报告一条闭合路径。任一错误使 ready 和 waiting 为空，禁止按部分图调度。检查只覆盖当前快照，无法证明历史迁移或业务验收有效。
