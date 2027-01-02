# SDD 调度权与工单写入

独立单票持有人和编排者争用同一 Feature 调度权与工作区写权。委派时实施者只读[权威工单](ticket.md)。本契约的编排者指持有工具写权的 sdd，原生 implement-spec 组织执行，不持有凭据。

指定真实可写的工作区根目录，别名解析到同一路径。工具按目录互斥。嵌套目录、不同挂载或外部工具无法确认隔离时串行执行。

## 只读会话识别

任务暂停、中断或上下文压缩后恢复，先运行 `python -B scripts/sdd.py session FEATURE [--root DIR]`。`--cannot-return` 仅为兼容旧调用，不再具有授权或前置语义。单票和多票共用两份占用中的 session 字段。可信宿主适配提供 machine、host、thread 三个标识，无法核实时写 null。旧记录缺字段仍可读。凭据仅存摘要。

- `unoccupied` 表示 Feature 没有占用，仍须按原流程取得写权。两份活动记录冲突时停止核查。
- `continue` 表示 `SDD_TOKEN` 校验通过，可以跨会话沿用原权；后续操作仍执行原有工作区、工单、认领签名、证据和版本检查。`identity` 仅提示 same、different 或 unknown，不阻止有效凭据续接。
- `manual` 表示不能沿用原权。响应同时给出 `identity`、`credential` 和 `options`。非原会话或身份未知且凭据缺失时提供 provide_token、force_transfer；原会话凭据缺失或任意身份凭据无效时只提供 force_transfer，主动引导人工换权。
- 选择提供凭据时，只通过当前会话的安全环境注入 `SDD_TOKEN` 后重新运行 session。不得写入工单、日志、命令参数、项目文件或委派上下文。当前会话只保留本次可用凭据，不新增持久化。
- 选择 force_transfer 只启动[只读预检](execution-recovery.md#遗失凭据预检)，不代表授权。所有换权均须人工明确授权；可信原会话也不得自动换权。

当前未核实 Codex 可信线程接口，实际宿主默认将身份记为 unknown；环境变量、run 和超时均不能证明归属。模拟适配只验证分支行为。

需核查跨会话现场时见[跨会话恢复](execution-recovery.md#跨会话恢复)。凭据遗失、换权或异常释放时查[写权恢复](execution-recovery.md)。

## 命令

从技能根运行 `python -B scripts/sdd.py 子命令 参数`。以下单票与编排命令支持 `--root`。成功退出 0 并返回 JSON，运行冲突退出 1 并返回 errors。参数错误由 argparse 报告。

### 独立单票

首次 single-claim 要求全图恰有一票。认领后按需[建立基线](#建立基线)，自动释放前也须通过[封存检查](#释放与历史核查)。先运行一次 status，核实 ok、就绪状态、原件和工作区。

- 必须显式提供身份、工作区和已读原件快照（纳秒修改时间及文件字节 SHA-256）。
- 可省略 run、票号和 base，分别生成随机标识、推导唯一票号、读取已确认仓库根的 HEAD。

1. `single-claim FEATURE [ISSUE] [--run RUN] --workspace DIR --worker NAME [--base REV] [--branch BRANCH] --mtime-ns NS --sha256 HASH` 仅接受 ready 的 pending 票。在同一组锁内核对快照、取得两项独占权并认领。单票模式写入签名认领，切换更新命令仍须最终验收。成功返回 token、status、mtime_ns 和 sha256。凭据仅保密传给自己的写命令。写票失败且工单和占用仍可核实时撤销本次新增占用。
2. `single-update FEATURE ISSUE --worker NAME --from OLD --to NEW --mtime-ns NS --sha256 HASH` 使用 SDD_TOKEN，沿用下方 update 的身份、原因、解除条件和验收检查。写 Evidence 后重新核实原件并取最新快照。独立关票须在票内提供最终范围和工程规范、行为符合度两轴结论。待集成用 implemented，保留占用。成功转 resolved、blocked 或 pending 时自动释放。失败先复读原件与占用，不在失败处理里无条件释放。若票已更新而释放失败，原持有人核实无活动认领、两份记录一致后才可单独 release。

single-update 仅接受原单票持有人的活动签名认领。认领后获批追加独立票，不影响原票按原条件验收和释放。原票或前置需求变化时停止推进，核实后退回待认领或记录阻塞。单票模式绑定两份占用记录直到释放，仅允许更新原活动认领，禁止重开或解除阻塞。即使用普通 update 退回 pending、清除票内认领，原凭据仍不能执行 claim。普通 update 不自动释放，核实无活动认领后须执行 release。释放后由 implement-spec 组织多票实施，sdd 按最终组合版本联合验收，单票通过不代表整项完成。

普通中断无需 execution.yaml。保留原件、未提交修改和证据。原持有人须人工核实执行者活性、两份占用、凭据、工作区、分支、提交、集成和证据，一致后才续做。失联和超时不构成授权。凭据遗失仅按上述会话恢复门禁办理，现场不明即停。

### 编排

简单串行逐票核实就绪状态，复杂并行另按[动态排程](../capabilities/orchestration.md)刷新。schedule 和 dispatch 只读，不能代替写权检查。认领前由调度权持有人复读现场并核实资源登记，快照变化时重新排程。

1. `acquire FEATURE --run RUN --workspace DIR` 原子竞争调度权。仅成功方收到随机 token。保密保存，后续写命令仅在编排者子进程环境传入 SDD_TOKEN。不要写入工单、日志或委派上下文。run 和 worker 是标识，不能替代凭据。
2. `claim FEATURE ISSUE --worker NAME --base REV [--branch BRANCH] --mtime-ns NS --sha256 HASH` 与 single-claim 一样，必须提交已读原件的纳秒修改时间和文件字节 SHA-256。任一不符即停止，核实外改前不得刷新参数重试。只接受全图检查通过且 ready 的工单。记录执行实例、实施者、UTC 开始时间、基线、集成工作区、可选分支和认领签名。签名绑定票号和认领字段。
3. `update FEATURE ISSUE --worker NAME --from OLD --to NEW --mtime-ns NS --sha256 HASH` 使用认领或上次更新返回的 status、mtime_ns 和 sha256。已有工单须先核实原文再取纳秒时间及文件字节摘要。活动认领必须匹配实施者和执行实例。转 blocked 须传 `--reason` 和 `--unblock-when`。安全释放、解除阻塞或重开回 pending 须传 `--reason`。推进至 implemented 或 resolved 要求前置均已解决。两条 resolved 路径均经 [require_acceptance](../../scripts/lib/ownership.py) 检查。
4. `release FEATURE` 仅允许当前凭据持有者在无 claimed 或 implemented 工单时执行。再次 acquire 产生新凭据，旧凭据失效。进程退出、超时、同名 run 均不转移所有权。

### 主 Agent 本地授权落地

主 Agent 在可信宿主核实业务范围、提交、自检和全部写入者交回情况后逐票授权。下例只打印位置。MAIN 取已核实的集成根，跨分支也用集成根。实际读取使用已核实的工作区，不接受环境、项目、CLI 或旧系统配置指定位置。

```sh
python -I -B - "$MAIN" <<'LOCATION'
import hashlib, os, pwd, sys
from pathlib import Path
home = Path(pwd.getpwuid(os.getuid()).pw_dir)
key = hashlib.sha256(os.fsencode(Path(sys.argv[1]).resolve(strict=True))).hexdigest()
print(home / ".sdd-host" / key / "landing.json")
LOCATION
```

1. home 归当前账户且组和其他用户不可写。在所有工作树外建立上述两级私有目录（0700），以 0600 独占新建普通文件，完整写入后再预览。禁用链接。确保同账户没有不可信写入者，同一工作区串行发布。
2. JSON 按[宿主校验](../../scripts/lib/landing_host.py)填写。issue 为票号字符串，ticket 为当前票的 [inode, mtime_ns, SHA-256]，前两项用整数。claim 取认领签名，target 为集成分支，source 为实施根绝对路径，scope 写明批准范围，writers、returned 分列全部写入者和已交回者。checks 为 ["diff-check"]，涉及工程预检入口时追加 "preflight"。串行 sync 为 {}。跨分支另核实 sync 同步记录、trial 隔离根、branch 试合并分支和 tree 预期合并树。commit、expected_head、self_check 与请求一致。
3. 从技能根执行 `python -I -B scripts/sdd.py integrate FEATURE ISSUE < request.json`。请求包含 run、workspace、base（当前集成头）、commit（实施提交）、expected_head（预期集成头）、self_check（自检依据）。核实预览后把 ticket_version 内的 mtime_ns、sha256 和顶层 revision 加入原请求，另加 authorized、host_confirmed 两个布尔真值，再加 `--apply` 执行。缺授权不登记，变更后重新核实并预览。完成或撤权时由宿主移走授权文件。落地不代替独立验收。

## 写入与恢复边界

本地文件系统须支持目录 flock、同目录原子交换和排他创建。macOS 使用 renamex_np，Linux 使用 renameat2，接口或文件系统不支持时停止写入。Feature 下的 .sdd-owner 与集成工作区下的 .sdd-writer 保存同一占用记录，mode 为 single 或 dispatch，凭据只存摘要，释放后内容为 null。缺少 mode 的旧占用可按原门禁收尾和释放，新增认领须释放后重新 acquire。两把锁内串行更新，第二次写入出现 I/O 错误时核对现场再回滚首份记录。跨目录写入没有崩溃事务保证。记录缺失或不一致、凭据丢失时停止并核实现场，禁止按超时接管。

写票前后核对两份占用记录和工单图的文件标识、纳秒修改时间和 SHA-256。保留正文原始字节和无关 YAML 字段值，头部排版和注释可能变化。

临时文件同步后，首次发布采用排他创建。更新已有文件时原子交换两个路径，再按写前快照校验换出的原件，复核新文件后才清理原件。若换出的原件不符，仅在目标仍匹配本次候选版本时尝试换回，并核对换回的候选文件。冲突返回失败，保留现场。恢复未确认时按诊断核查两个路径，不要直接重试。

目录锁只约束协作写入者。交换到恢复之间可能短暂读到候选版本。目标再次变化时不强行回写，绕过锁的持续写入或进程中断仍需人工核查。

## 建立基线

仅在需要跨会话恢复证据或多工作区时，由持有 SDD_TOKEN 的负责人调用[基线工具](../../scripts/lib/recovery/baseline.py)。仍以工单为唯一进度来源。没有 execution.yaml 时无需补建。存在时每条基线须声明整数 format_version: 1，写入时一并签名。读写均只支持这一版，任一记录版本未知、损坏或缺失时，停止调度、恢复和归档，保留原件供人工核实，仅在明确授权迁移且复验通过后继续。

在认领时用完整提交号作为 base，独立 worktree 指定实施分支。核实自建资源来源，把基线验证结果放在 Feature 的 evidence/ 下。认领后、动工前运行 `baseline FEATURE ISSUE --workspace 实施根目录 --evidence evidence/base.txt`。两个工作区须同仓、干净、位于同一起点。已有修改先保留并另行隔离。工具按认领签名向 execution.yaml 追加一次签名基线，绑定实施者、工作区、分支、起点、要求摘要及证据路径和摘要。建立基线前逐份确认当前 Spec 材料归属。新签名的 documents 记录 spec.md、design.md、state.yaml 和旧 plan.md 的缺席状态或 inode、纳秒修改时间和 SHA-256。恢复时同内容外改也保留现场。旧签名按原字段验证，缺少 documents 时若有可选材料，先人工核验。state.yaml 只提供线索，不能代替工单、授权或验收证据。

检查工作区时，工具同时枚举 Git 忽略的 .sdd 材料，不改忽略规则。建立基线和安全重分配时，所有任务均可按[临时证据清理](finish.md#临时证据清理)豁免逐份核实归属和内容的未跟踪阶段记录。该豁免不授予删除权。除此之外，仅放行未跟踪的集成工作区占用记录和仓库根 .sdd/ 下当前 Feature 已核实的材料，包括 .sdd-owner、spec.md、design.md、state.yaml、旧 plan.md、通过工单图检查的工单、已核实的 execution.yaml、基线证据、签名或历史摘要绑定的证据及工单明确引用且路径和摘要已核实的外置材料。无关票旧的内联结论不阻断恢复。其他 Feature 的正式材料、未引用的正式证据、未知文件和已跟踪或已暂存的变更仍阻止建立基线或安全重分配。

## 跨会话恢复

正常路径见[建立基线](#建立基线)和[释放](#释放与历史核查)。跨会话无法沿用原流程时查[恢复建议](execution-recovery.md#跨会话恢复)。

## 释放与历史核查

快速实现与普通单票中断后默认人工核实。没有增强记录时，释放不创建执行文件。仅含 base 且只声明格式版本的旧占位项原样保留，可继续人工流程，不能作为增强恢复依据。check 和 status 不加载写入、恢复或归档模块。

显式 release 和 single-update 自动释放共用以下步骤。

1. 持有两把锁，核实当前凭据、两份占用和工单图，确认没有 claimed 或 implemented。用当前凭据逐条验证本次基线签名，复核每份基线证据和工单 Evidence 中 references 的路径与 SHA-256。旧版签名基线可由原持有人核验，缺少票号时保留原字段，不推测对应工单。
2. 在同一个 execution.yaml 中原子替换本次记录。顶层活动项以认领签名为键，新基线含票号。历史项以 sealed- 加占用记录摘要为键，同名 run 分开保存。每项保留整数 format_version 1、run、started_at、baselines、references、封存签名和内容摘要。历史不保存 Token。保留已引用的证据原件，新证据使用新路径。
3. 复核封存结果再清空占用。封存前失败保留原记录。封存后中断且占用仍一致时，原持有人核查工单、现场和证据后用原凭据重试 release，工具复验本次封存签名，不重复封存。单票可能已完成状态更新，先复读原件。两份占用不一致、交换残留不明或凭据遗失时停止，人工核查，禁止自动接管。

新实例须重新认领并建立自己的基线。来源或摘要异常时停止，按[历史核查](execution-recovery.md#历史核查)处理。

## 批次建议

见[排程与派工](scheduling.md#批次建议)。

### 同仓试点（默认关闭）

见[试点预检与接收](scheduling.md#同仓试点（默认关闭）)。

## 凭据遗失后的异常释放

仅在无法正常释放时查[异常释放的条件和预检](execution-recovery.md#凭据遗失后的异常释放)。
