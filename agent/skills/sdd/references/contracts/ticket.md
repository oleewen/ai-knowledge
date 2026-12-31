# SDD 工单与依赖

从[模板](../../assets/ticket-template.md)复制并替换示例，保存至活动 Feature 的 `issues/<id>-<slug>.md`。文件名首段是非空字符串编号，保留前导零，Feature 内唯一。新增前置分配新号，只改依赖方引用。例如给 02 添加 05 时写 `blocked_by: ["05"]`，原有下游仍引用 02。

- **版本**。YAML 头以独占行的 `---` 开闭。新建须声明 format_version: 1（整数），读写只支持此版本。版本未知、损坏或缺失时保留原件，仅供人工查阅。须另获迁移授权并复验后才能使用，不能从包版本推断兼容性。
- **字段**。字段不得重复。必填 id、type、status 和字符串列表 blocked_by。type 仅限 task 或 verification。依赖引用本地编号或同一 Feature 的 `spec-demo#02`。父规格和外部议题只作关联，放在工单目录外。
- **正文**。保留一级标题和非空二级章节 Outcome、Acceptance Criteria。二级标题不得重名，围栏示例中的标题不划分章节。按需补充约束、协调、验证和决定，执行记录追加到 Evidence。
- **验收条件**。每个非空行只写一个单行复选框，换行限 LF 或 CRLF。

## 设计批次

[发布输入](../capabilities/tickets.md)的 units 将每个稳定单元编号映射到二元数组，依次为票号和前置票号列表。confirmed 是已确认单元编号数组。tickets 每项在原八字段上增加 snapshot，须为 task，与 units 一一对应。协调者核对所列范围与原设计一致。脚本检查声明的映射、依赖、确认范围和合并后的全图。

snapshot 的 unit、source、version、requirement、design 分别记录稳定编号、来源、该片段版本、需求与局部设计。shared 以「编号 版本」为键、约束正文为值，同一编号全图版本和正文一致。各值使用非空字符串。Outcome 内的 SDD-Snapshot-v1 行依次包含 SHA-256 和按键排序的 UTF-8 JSON。工具生成并回读，禁止手改摘要。有设计时须保留 Verification 和 Evidence。旧四节票仍按原格式读取。

设计批次的批准摘要额外绑定确认范围及当前 spec.md、design.md 文件内容。发布前变化须复核，批准摘要不证明授权。发布后单票需求摘要只使用票及前置中的有效内容，忽略 Evidence 和规划文件。

## 实施依据

实施以当前工单、相关前置、有效决定和正式约束为准。批准的变化先落到受影响工单。发现 `spec.md`、`design.md` 或旧 `plan.md` 变化时，先按[增量修订](change.md)核实影响。规划文件不直接计入单票摘要。

旧版包含规划文件的摘要不能自动迁移。已有旧认领须暂停交接，核实原持有人、执行标识、工作区、基线和在途改动，保全成果。确认无并发写入后，由原持有人按执行契约注明原因退回 pending，重新确认工单、依赖和正式约束后再认领。归属或凭据无法核实时停止并报告，不抢占、不手改签名。

## 状态与就绪

唯一生命周期字段 status 通常按 pending → claimed → implemented → resolved 推进。独立单票按[执行契约](execution.md#独立单票)可直接从 claimed 验收到 resolved。

- claimed 或 implemented 遇实际障碍可转 blocked，头部必须写非空字符串 reason 和 unblock_when。
- 障碍解除、安全释放或重开已验收票后回 pending。重开须记录原因。写入方应拒绝非法迁移并保留原件。

正常等待保持 pending。只有全部前置均为 resolved 且历史验收有效的 pending 票才进入 ready。标签和本票勾选状态不决定就绪。必要决定和共享契约应显式建为前置票，未编码的业务条件由 sdd 在认领前核实。委派时仅 sdd 维护状态。

## 需求变化与重开

保留初始版本与历次决定，在原 Spec 更新当前有效内容。在当前票正文 Decisions 记录决定来源、影响范围和新要求，同步更新 Outcome、Acceptance Criteria 和约束。已有决定的遗漏直接补票。新增业务取舍只暂停受影响工作，写明待用户裁定的问题和解除条件。独立能力另开票，缺陷重开责任票或关联修复票。

认领时把[单票需求摘要](acceptance.md)写入签名保护的 claim.requirements_digest。摘要包含本票和全部直接与间接前置的类型、依赖、重开标识及 Evidence 外正文，忽略验收勾选、状态、认领和证据。进入 implemented 或 resolved 前重新计算并检查前置验收。旧认领缺摘要或不匹配时，保留现场，评估后安全释放并重新认领。文件版本检查仍须通过。旧版有依赖的票须核对新摘要后再使用证据。

通过 update 把 resolved 退回 pending 时写明原因，工具生成新的 reopen_id。按[变更传播](change.md#下游影响判断)复核下游。

## 只读检查

status 与 check 判定相同。无票返回空集合。每次请求只解析各票一次，依赖、验收和状态推导共用快照。写前仍须独立复核文件版本。

重复编号报告双方文件，缺失引用报告依赖方与目标，循环报告一条闭合路径。任一错误均清空 ready 和 waiting，禁止按部分图调度。检查仅覆盖当前快照，无法证明历史迁移或业务验收有效。

## 预览与发布

发布须先预览再传入批准摘要。新 Feature 尚不存在时可直接预览，获批后创建同一路径的空目录再发布。

`criteria` 至少填一项，每项为非空单行文本。多项分别放入数组，每项生成一个复选框。纯空白、CR、LF 和 Unicode 换行符都会使整批预览或批准发布在写入前失败，不自动拆分。手工编辑时每个非空行须写成 `- [ ] 条件`，完成后可勾选为 `[x]` 或 `[X]`，禁止续行。

从协调技能目录调用，FEATURE 为指定活动目录的绝对路径。有设计时按[批次示例](../capabilities/tickets.md)传 JSON 对象。无设计时如有 spec.md，批准摘要绑定其文件字节哈希。无规格文件沿用原摘要。无设计时标准输入传 JSON 数组，每项按[共享模板](../../assets/ticket-template.md)只提供以下八个字段。其他字段会使整批失败，格式版本由模板提供。

```json
[{"id":"01","slug":"cancel","title":"取消订单","type":"task","blocked_by":[],"outcome":"客户可取消待付款订单","criteria":["B1 DELETE /orders/7 返回 204"],"verification":"查询订单状态为已取消"}]
```

```bash
python -B scripts/sdd.py publish "$FEATURE"
```

- **编号**。脚本只新增票。初次从 01 起分配未用数字字符串，补票从最大编号后追加。保留旧 ID，调整旧票前置另走需求变更流程。
- **预览**。统一入口返回 JSON，files 为文件全文，publishable 表示结构与确认范围检查结果。approval 绑定目标绝对路径、新文件名及全文、现有工单需求和依赖。新目标预览不建目录。向用户展示预览并保留该次摘要。
- **批准**。按[发布授权](../capabilities/tickets.md)核实后将同一 JSON 输入传给 `python -B scripts/sdd.py publish "$FEATURE" --approved "$DIGEST"`。摘要只比对内容，不能代替授权。需求、依赖、重开标识或目标改变须重新预览并确认，不得自行重算摘要继续发布。仅状态、勾选或证据变化时只复检。
- **写入**。脚本在临时副本合图检查，锁内逐票排他新建，写后在进程内重读并输出 status。外改停写。中断时核对已写、待核实和未写清单，再用 status 复查现场。

比对实际文件、dependencies、ready、waiting 和批准表，回读正文核对覆盖与接口，报告路径、图和未覆盖范围。检查通过仅证明结构有效。
