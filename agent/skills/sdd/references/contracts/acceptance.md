# SDD 验收与完成

仅验收时报告判定和缺口，保留活动目录，不执行交付。按[工单契约](ticket.md)逐项核实工程规范和批准行为。负责人保留原输入、预期和实际输出。关键规则、边界、跨票行为和已知反例分别记录结果、用例名和证据位置。已复现的失败即使未进套件也须登记。工具只检查结构和一致性，不能判断真伪。

## 选择验收材料

先按发布记录、原票、执行记录与恢复线索核实历史。整体验收（含仅剩一票）、`status` 判定完成和归档预检、执行均须在现场上下文中提供独立核实的 `published_issues` 字符串编号列表。不得从现存工单反推清单。清单缺失、重复或与现场编号不符时阻断。指定工单的局部验收无需清单，不能据此认定整项完成。已发布票缺失、来源不明或与现场冲突时停止，不能删除残留材料来改走无票路径。

- 无票须由主 Agent 核实从未发布，传入明确的空列表、非空 no_tickets 依据、inputs、scope、verifier 和 verified 真值。存在 issues 目录、执行记录或工单恢复线索时先核清，不能仅凭空图放行。
- 有活动产物的无票任务使用 evidence/acceptance.md，按模板填写版本 1、上述依据与非空 results 实测列表。requirements_digest(feature) 绑定 spec.md、design.md 现有内容。通过后才可按[收尾契约](finish.md)申请归档。
- 无活动产物时用 `acceptance_errors(None, context=context)`。传入 workspace 绝对路径，在 context 的 direct 中提供同一工作区的直接记录，省略 requirements 和外置引用。先核实自定义根与外部发布历史，工具仅排查当前工作区默认根的活动目录。通过后直接交付，不建目录。
- 单票核实票内记录，多票逐票复核再检查联合报告。旧记录按下文兼容条件读取。

设计时预分析，实际变更在验收前做正式影响分析。现场 changed 为真时，以 impact 传分析依据，记录的 impact_analysis 须一致。gaps 和 high_risk_findings 记未闭合关键缺口和高风险发现，非空阻断。按[证据契约](evidence.md)重新核验受影响项。

现场用 main、implementers 列表和 verifier 标明主 Agent、实施者与验收者，记录写相同 verifier。复杂并行、高风险、跨模块、跨系统分别标记 complex_parallel、high_risk、cross_module、cross_system。任一为真须独立验收，验收者不能是主 Agent 或实施者。其余由主 Agent 验收，默认标识为 main。主 Agent 核实身份、风险和实测依据，决定是否交付。旧记录缺少身份字段时须人工核实。

## 记录

每票在唯一二级 Evidence 章节保留一个 yaml 围栏，按[模板](../../assets/acceptance-template.md)填写。嵌套示例不计。验收记录独立声明整数 `format_version: 1`，不改变工单头或恢复记录。按当前实际票数选材料。单票即使由他人独立集成验收也只用票内 Evidence，不另建统一报告。Acceptance Criteria 每个非空行只能写一个 `- [x] 条件`，实际通过才勾选。单票 results 是按条件顺序一一对应的非空字符串列表。

多票另在 Feature 的 `evidence/acceptance.md` 写唯一统一报告。新版 results 为票号到组合复验结果的映射，例如 `{"01": "预览拒绝改名", "02": "恢复后原件一致"}`。键必须是字符串，与全图精确匹配，拒绝重复、遗漏、额外编号和空结果。票内版本、工作区摘要或环境与最终现场不同的，统一报告须在 equivalence 中按票号说明等效性依据。

- 每条记录必填 version、dirty、requirements、environment、commands、results 和显式 verdict。仅通过时写 `verdict: pass`。非最终工单可省略 standards、behavior，填写时必须通过。最终记录两轴均须为 pass，审查依据写入结果或引用。
- 无异常可省略可选字段。输入和范围无法从结果看出时写 inputs、scope。有限覆盖须写非空 limitations。必要反例用 counterexamples 将用例名映射到非空实测结果。不得以省略字段隐去失败、例外或外置材料。
- references 将相对 Feature 的 `evidence/` 下文件路径映射到文件字节的 SHA-256 小写十六进制，拒绝越界、符号链接、空白及漂移。
- baseline 和 failures 分别记录基线和当前所有失败。键为稳定用例名，值为 inside、outside 或 unknown。仅基线同名且两次均为 outside 的历史问题可按项目门禁保留，原因未知不得宣称无回归。其他失败阻断。用户明确接受时按用例写 `exceptions: {rename: {scope: "仅预览", authorization: "用户决定 4"}}`，负责人核实适用范围与授权原文。
- 例子中沿用 PD-SALE 旧清单，依次预览原件、改为 PL-SALE、恢复原件，期望退出码 0、1、0，逐次核对源文件内容与修改时间。改名仍成功须写 `failures: {rename: inside}`，保留输入并交责任票修复。

## 实施边界与旧记录

实施后按[实施依据](ticket.md#实施依据)验收。规划文件变化先按[增量修订](change.md)传播，受影响结论在重评前暂停使用。仍须独立核实正式约束。

无 format_version 的记录按旧契约读取，保留 inputs、limitations、baseline、failures、exceptions 和最终 scope 要求。旧统一列表每项须以票号、空白和实际结果开头，逐票唯一且完整。旧单票另有报告时两份都须通过，现场和已声明审查、范围须一致。新版单票与独立报告并存、版本未知、冲突或覆盖不明均阻断结案。只读检查不改原件，迁移须先取得用户逐票批准并复验。

旧摘要含规划文件时不能自动迁移。仅验收时报告判定和缺口，保留活动目录，不执行交付。按[工单契约](ticket.md)复核旧认领。对照当前工单、依赖、正式约束和候选版本核实旧证据与统一报告，复验受影响项后据实重记，禁止只替换摘要。

## 只读接口

从技能根导入 [scripts.api](../../scripts/api.py)。验收使用下列调用，内部快照、工单图和最终验收开关由工具管理。

feature 为活动目录绝对 Path。用 `current_context(feature, supplied)` 取得现场。传入本次实际执行的 commands 字符串（每行一条），可用 required_commands 列表核对必要命令。未执行或未通过时传 `verified: false`。工具不执行报告中的命令。当前验证者须独立确认执行结果，禁止从旧报告反填。可把本次已知的 limitations、counterexamples、failures、references 一并传入核对。接口用 context 字典，命令行用 SDD_ACCEPTANCE_CONTEXT JSON 对象。

- **版本和工作区**。优先核对活动占用绑定的集成工作区和对应写权记录。也可在 supplied 或 SDD_ACCEPTANCE_CONTEXT 中用 workspace 传已核实的候选工作区绝对路径。两者冲突、已指定目录不可访问或占用不一致时停止。均缺失时才从工单目录向上定位。外置工单跨仓验收时沿用 current_context 返回的 workspace，释放后复查或归档须再次确认候选路径，不从历史记录推断写权。Git 项目核对完整 HEAD。dirty 填 clean 或状态、暂存与未暂存差异、未跟踪内容的 SHA-256 摘要。排除 .sdd-writer 和默认 .sdd 目录或自定义根下当前 Feature，避免记录自身改变摘要。无 Git 时显式提供 version 和 dirty。
- **环境**。environment 默认取系统、架构和 Python 版本。验证环境不同或涉及其他依赖时显式提供实测环境。现场不一致须复核，重跑受影响项和必要检查。

1. 每票 requirements 填 `requirements_digest(feature, issue)`，issue 为编号。摘要覆盖本票及递归前置票的类型、依赖、重开标识和除 Evidence 外的正文，忽略验收勾选。有效决定和正式约束写入受影响工单。更新前用 `acceptance_errors(feature, issue, context=context)` 检查拟完成票的落盘证据，空列表才通过，生命周期和归属另查。独立单票认领在预检、恢复和关票时均检查最终两轴，途中追加其他票也不降级。普通编排票可先按阶段验收。
2. 统一报告 requirements 填 `requirements_digest(feature)`，同时绑定所有票的证据。勾选或追加执行证据不改变单票需求摘要，验收仍检查勾选和证据，证据变化后须复核统一报告。各票可在不同版本验证，负责人须核实与最终版本的等效性并在统一报告逐票说明。归档前用 `acceptance_errors(feature, context=context)` 检查全图、每票和最终记录，另查认领、冲突和引用。
3. check 和 status 的 ok 表示读取与图检查结果。无票有报告时按验证结果区分 verifying 和 completed。其余 state 从空集 draft、全待办 ready、可推进 implementing、无法推进或图错误 blocked 推导，blocked 字段单列障碍。全 resolved 时按 acceptance_errors 区分 verifying 与 completed。显式读取根下 archive 中的 Feature 得到 archived，证据通过才标记完成，否则验收和交付均为 unknown，排除在活动定位之外，不重新认领或恢复实施。归档成功后若记录缺失，仅核实并补录、处理遗留清理，不重放已完成操作。请求交付时按[本地收尾](finish.md)统一确认，未获批准保留活动目录。对外发布须另行授权。

## 按候选逐票结案（隔离联验）

沿用 C01 v4 的写权和现场快照、C02 v4 的签名集成记录、C03 v5 的工程验证结果。旧活动任务继续使用原工具。结案和独立复核按需加载 `startup.COMPLETION_POLICY(feature, head)`。独立单票直接验收和无票路径保持原规则。

1. 主 Agent 先调用 `complete FEATURE`。标准输入 JSON 提供 run、workspace、base、candidate、published_issues、targets 和 evidence（本轮证据引用）。base 和 candidate 均填当前完整提交号。现场上下文沿用上文规则。清单须与独立核实的批准范围、发布记录和现场票图一致。
2. 核对 ready、blockers 和 revision 后，在相同输入中追加 revision、authorized 和 host_confirmed 真值，再用 `--apply`。只按依赖顺序写合格的 integrated 票，resolved 列出本次写入。中断后重新预览，复核已结案票，不改写仍有效的记录。现场变化即停。
3. acceptance_errors 单列整体障碍。仅 acceptance 为 completed 才通过。delivery 仍为 pending，保留调度权与工作树，交付另行授权。

### 受信任启动器

由协调者固定可信 Python 和独立部署的 `completion_reader.py` 绝对路径（下例分别为 PYTHON 和 LAUNCHER）。从候选工作区根运行，宿主、匹配版本的 SDD 技能、依赖及工具链均须位于候选之外，禁止候选写入或指定这些路径。候选工作区与宿主仓根、独立部署的适配器和技能目录不得相同或互相包含。回读前须核对票据认领的工作区根与启动时的实际目录一致。启动器从自身所在的宿主树加载只读 R03 适配器和配套技能，分派前注册一次。普通技能包无需携带宿主代码，未注册时不得判定结案成功。

允许宿主通过 skills 指向独立安装，安装也可通过 modules 指向独立共享库。启动器在导入和注册前核对解析后的部署根与候选工作区互不包含，检查 dev/testing、技能 scripts、共享 core/foundation/common 及包入口。模块树内禁止符号链接，包括延迟导入的回执模块和字节码缓存。各导入目录不得提供遮蔽上述包的同名副本。协调者须保证运行期间部署内容不变。

```bash
"$PYTHON" -I -B "$LAUNCHER" complete "$FEATURE" < "$PREVIEW"
"$PYTHON" -I -B "$LAUNCHER" complete "$FEATURE" --apply < "$APPLY"
"$PYTHON" -I -B "$LAUNCHER" status "$FEATURE"
```

请求文件由协调者在候选之外保管，按上文分别准备预览和写入请求，核准预览后才执行第二步。三步沿用已核实的现场环境。核验只回放授权中 E10 的套件计划并重读现场输入及回执，禁止运行候选脚本或从候选导入核验器。缺失入口、授权或现场不符时停止结案。

### 宿主授权

独立协调者按 OS 当前账户的真实 home 写入 `.sdd-host/<key>/completion.json`。与 E05 的 `landing.json` 同目录，key 是集成工作区规范绝对路径的文件系统编码字节的 SHA-256 小写十六进制。home 不可由组或其他用户写入，两级目录用 0700，文件用 0600。各级归当前用户所有，拒绝链接和项目内授权。路径不从环境、项目或标准输入读取。撤销时撤回授权文件。预览、逐票写入和独立验收都复核授权，换件须重新预览。

授权为 JSON 对象。宿主独立核实身份、发布清单、实测及兼容材料，禁止从目录现状或调用方声明反填。授权文件只允许可信协调者写入，同账户的非可信任务须由宿主隔离写权。

- feature 为规格目录的规范绝对路径。candidate、published_issues、evidence 与结案请求一致。context 为本轮验收上下文，含 workspace、commands、environment、main、完整 implementers、verifier、high_risk、published_issues、impact 和 E08 的 review_plan。现场沿用同一上下文。实施者须覆盖认领及签名交回名单。
- verification 保存同候选 `review FEATURE --verify` 的 E10 实际输出。按准备起点、票级落地版本、范围、目标、检查结果和 E08 结论核对。直接执行须有执行命令，回执须能复读当前轮次、工程输入、基线和对应报告摘要。完整回归同时核对 full 和 integration。
- tickets 按编号提供 authority（该票 E05 授权文件的 SHA-256）、review（与票内一致的 E08 双轴记录列表）、checks（已通过的检查标识列表）和 results（逐条件实测列表）。按签名落地核对每票起点、合入前版本和落地头。主协调者、实施者和独立验收者均不得承担审查，高风险双轴人员不得重合。
- overall 提供 review、verifier、verdict（pass）和 report（SHA-256）。多票按 `evidence/acceptance.md` 原始字节计算，整体审查独立覆盖全票及接口。单票按解析后的票内 Evidence 正文 UTF-8 字节计算，沿用 E08 单票合并审查条件，票内须有独立验收者和正式影响分析。新版单票另有统一报告时阻断写入。缺整体依据可保留已完成的逐票结案，整体验收仍待核实。
- consumers 按 F01～F06、R06 列出实际消费方。独立核查安装闭包、版本锁、历史样本和遗留调用。compatibility 提供 candidate、auditor、legacy_calls、gaps，以及 migration 下每个接口每个消费方的证据。signature、recovery、upgrade、installation、history 分别保留签名、恢复、升级、安装和历史回放依据。每份依据沿用非空 references 映射，实读文件核对摘要。未处置调用或缺口阻断完成。

正常释放前由宿主在整体验收通过后独立留存该候选的全票原件摘要。释放后只读复核时，以 sealed_tickets 提供文件名到 SHA-256 的映射，不能从当前工单反填。复核空闲标记、历史记录、同候选证据及工单原件，不据此恢复写权。

## 同仓试点（默认关闭）

仅本项目经维护者授权、保护核对、前批证据与独立覆盖确认后启用。协调者在验收前固定集成候选完整提交号，向 current_context 传入 version、实际 commands 和 pilot_issue（本票字符串编号，统一验收指定本轮一张已完成票作为工作区依据）。仅在协调者环境提供 SDD_TOKEN，禁止写入上下文或证据。复核、更新和 status 均沿用本次上下文，命令行通过 SDD_ACCEPTANCE_CONTEXT 传入。不得删去试点字段绕过失败。

工具要求活动占用、写权、认领和本轮签名 baseline 一致，复核该票需求与基线证据。即使工单位于其他工作树，也禁止以 Git 主工作树作为候选。只验收登记在工单同仓的独立集成工作树，按执行记录核对路径身份、分支和 Git 目录，核对 HEAD 与指定版本并拒绝脏树。验收前后分别采集并核对现场，执行结果和独立审查由负责人核实。异常时保留失败输入，停止接收，复验后另行申请恢复。释放或清理后不可凭历史材料恢复试点验收。未启用时保留外置工单和跨仓规则。

试点转入[本地收尾](finish.md)时，先在释放前用完整试点上下文核实 completed，保留结果和版本。仅在该核验通过且正常释放后，另对保留的交付工作区执行完整检查和两轴审查，按实际结果建立独立的交付验收上下文和证据，供归档使用。保留原试点证据，不得修改试点上下文充当交付验收。无法独立复验时停止清理和归档。

## 归档

验收通过不授予归档权。预检与执行见[归档](finish.md#归档)。
