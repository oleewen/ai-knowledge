# 实施中增量修订与重开

需求、设计或正式约束变化时，协调者在原 Spec 内继续，不嵌套启动 SDD。保留历史版本和决定来源，只确认新增取舍。规划文件的字节变化触发核对，单票的有效需求由批准后的工单及递归前置承载。

## 暂停与交接

1. 对照当前有效版本，列出责任票、共享约束的所有消费票和未编码的依赖。调用 scripts.lib.change 的 `plan(feature, roots)`，feature 用已解析的活动目录 Path，roots 为这些票号的列表。按 pause 暂停派工、接收和验收，独立票继续。结果为协调清单，调度器不会自动排除这些票。
2. 按 review 核查已有结果。将每票映射到 `(action, reason)` 后调用 `plan(feature, roots, decisions)`，在决定记录中保存理由、输入版本和受影响行为。按[工单契约](ticket.md#需求变化与重开)区分返工、仅复验和无影响。未核清不使用旧结论。
3. 通知 release 中的实施者停写，核实执行身份、授权、工作树、基线、提交和在途差异，保全未提交内容与证据。按[执行契约](execution.md)由原持有人凭原签名、worker、版本和原因用 update 退回 pending，单票用 single-update 后重新取得编排权。resolved 中仅 reopen 所列返工票退回 pending。归属不明、版本漂移或并发未停时保留现场，禁止抢占。

## 修订与恢复

1. 在原 spec.md、design.md 更新有效内容和变更历史，旧 plan.md 有差异时核实适用范围。按批准版本核对 `versions(feature)`，保留修订前副本。用发布渲染器生成候选，更新 Outcome、验收条件、Verification 及设计快照，保留 Decisions、用户差异与原 Evidence。共享约束的所有相关快照一批核对。
2. 编排权持有人调用 `revise(feature, drafts, expected, token)`。drafts 将原票号映射到完整工单字节，expected 为核准时的 versions 返回值。只替换 pending 票正文，沿用原头部、依赖与单元编号。先核对全批，再逐票交换，跨票不保证原子性。中断即停，核对已写版本和归属后再续。回退也要重新授权并比对已写版本，只恢复本次变更。
3. 新增独立能力在原设计补单元，按[发布流程](../capabilities/tickets.md)预览并获批后向原图增票。复查全图，按依赖顺序重新认领，绑定新摘要。implemented 解领后即使仅需复验也须重新认领。resolved 仅复验时补实测，无影响时保留原实测并说明等效性，两者均按当前摘要记录 impact。按[验收契约](acceptance.md)刷新联合结论。未变的独立票保留原进度与证据。
