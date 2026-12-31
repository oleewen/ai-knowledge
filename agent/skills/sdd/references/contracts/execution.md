# SDD 调度权与工单写入

独立单票持有人和编排者争用同一 Feature 调度权与工作区写权。委派时实施者只读[权威工单](ticket.md)。本契约的编排者指持有工具写权的 sdd，原生 implement-spec 组织执行，不持有凭据。

指定真实可写的工作区根目录，别名解析到同一路径。工具按目录互斥。嵌套目录、不同挂载或外部工具无法确认隔离时串行执行。

## 只读会话识别

接续前运行 `python -B scripts/sdd.py session FEATURE [--root DIR] [--cannot-return]`。单票和多票共用两份占用中的 session 字段。可信宿主适配提供 machine、host、thread 三个标识，无法核实时写 null。旧记录缺字段仍可读。凭据仅存摘要。

- `unoccupied` 表示 Feature 没有占用，仍须按原流程取得写权。两份活动记录冲突时停止核查。
- `continue` 仅在三个标识可信且一致、SDD_TOKEN 校验通过时自动沿用原权，后续操作仍执行原有检查。
- `return` 显示本机原宿主和线程，先引导返回。仅在用户确认无法返回后加 `--cannot-return` 转人工预检，该确认不授权换权。
- `manual` 要求人工预检。异机、旧记录、凭据无效或归属不明均不得据此接管。换权须独立授权。

当前未核实 Codex 可信线程接口，实际宿主默认人工预检。环境变量、run 和超时均不能证明归属。模拟适配只验证分支行为。

凭据遗失、换权或异常释放时才进入[写权恢复](execution-recovery.md)。

## 命令

从技能根运行 `python -B scripts/sdd.py 子命令 参数`。以下单票与编排命令支持 `--root`。成功退出 0 并返回 JSON，运行冲突退出 1 并返回 errors。参数错误由 argparse 报告。

### 独立单票

首次 single-claim 要求全图恰有一票。先运行一次 status，核实 ok、就绪状态、原件和工作区。

- 必须显式提供身份、工作区和已读原件快照（纳秒修改时间及文件字节 SHA-256）。
- 可省略 run、票号和 base，分别生成随机标识、推导唯一票号、读取已确认仓库根的 HEAD。

1. `single-claim FEATURE [ISSUE] [--run RUN] --workspace DIR --worker NAME [--base REV] [--branch BRANCH] --mtime-ns NS --sha256 HASH` 仅接受 ready 的 pending 票。在同一组锁内核对快照、取得两项独占权并认领。单票模式写入签名认领，切换更新命令仍须最终验收。成功返回 token、status、mtime_ns 和 sha256。凭据仅保密传给自己的写命令。写票失败且工单和占用仍可核实时撤销本次新增占用。
2. `single-update FEATURE ISSUE --worker NAME --from OLD --to NEW --mtime-ns NS --sha256 HASH` 使用 SDD_TOKEN，沿用下方 update 的身份、原因、解除条件和验收检查。写 Evidence 后重新核实原件并取最新快照。独立关票须在票内提供最终范围和工程规范、行为符合度两轴结论。待集成用 implemented，保留占用。成功转 resolved、blocked 或 pending 时自动释放。失败先复读原件与占用，不在失败处理里无条件释放。若票已更新而释放失败，原持有人核实无活动认领、两份记录一致后才可单独 release。

single-update 仅接受原单票持有人的活动签名认领。认领后获批追加独立票，不影响原票按原条件验收和释放。原票或前置需求变化时停止推进，核实后退回待认领或记录阻塞。单票模式绑定两份占用记录直到释放，仅允许更新原活动认领，禁止重开或解除阻塞。即使用普通 update 退回 pending、清除票内认领，原凭据仍不能执行 claim。普通 update 不自动释放，核实无活动认领后须执行 release。释放后由 implement-spec 组织多票实施，sdd 按最终组合版本联合验收，单票通过不代表整项完成。

普通中断无需 execution.yaml。保留原件、未提交修改和证据。原持有人须人工核实执行者活性、两份占用、凭据、工作区、分支、提交、集成和证据，一致后才续做。失联和超时不构成授权。凭据遗失仅按上述会话恢复门禁办理，现场不明即停。

### 编排

按[动态排程](../capabilities/orchestration.md)逐票刷新。schedule 和 dispatch 只读，不能代替写权检查。认领前由调度权持有人复读现场并核实资源登记，快照变化时重新排程。

1. `acquire FEATURE --run RUN --workspace DIR` 原子竞争调度权。仅成功方收到随机 token。保密保存，后续写命令仅在编排者子进程环境传入 SDD_TOKEN。不要写入工单、日志或委派上下文。run 和 worker 是标识，不能替代凭据。
2. `claim FEATURE ISSUE --worker NAME --base REV [--branch BRANCH] --mtime-ns NS --sha256 HASH` 与 single-claim 一样，必须提交已读原件的纳秒修改时间和文件字节 SHA-256。任一不符即停止，核实外改前不得刷新参数重试。只接受全图检查通过且 ready 的工单。记录执行实例、实施者、UTC 开始时间、基线、集成工作区、可选分支和认领签名。签名绑定票号和认领字段。
3. `update FEATURE ISSUE --worker NAME --from OLD --to NEW --mtime-ns NS --sha256 HASH` 使用认领或上次更新返回的 status、mtime_ns 和 sha256。已有工单须先核实原文再取纳秒时间及文件字节摘要。活动认领必须匹配实施者和执行实例。转 blocked 须传 `--reason` 和 `--unblock-when`。安全释放、解除阻塞或重开回 pending 须传 `--reason`。推进至 implemented 或 resolved 要求前置均已解决。两条 resolved 路径均经 [require_acceptance](../../scripts/lib/ownership.py) 检查。
4. `release FEATURE` 仅允许当前凭据持有者在无 claimed 或 implemented 工单时执行。再次 acquire 产生新凭据，旧凭据失效。进程退出、超时、同名 run 均不转移所有权。

## 写入与恢复边界

本地文件系统须支持目录 flock、同目录原子交换和排他创建。macOS 使用 renamex_np，Linux 使用 renameat2，接口或文件系统不支持时停止写入。Feature 下的 .sdd-owner 与集成工作区下的 .sdd-writer 保存同一占用记录，mode 为 single 或 dispatch，凭据只存摘要，释放后内容为 null。缺少 mode 的旧占用可按原门禁收尾和释放，新增认领须释放后重新 acquire。两把锁内串行更新，第二次写入出现 I/O 错误时核对现场再回滚首份记录。跨目录写入没有崩溃事务保证。记录缺失或不一致、凭据丢失时停止并核实现场，禁止按超时接管。

写票前后核对两份占用记录和工单图的文件标识、纳秒修改时间和 SHA-256。保留正文原始字节和无关 YAML 字段值，头部排版和注释可能变化。

临时文件同步后，首次发布采用排他创建。更新已有文件时原子交换两个路径，再按写前快照校验换出的原件，复核新文件后才清理原件。若换出的原件不符，仅在目标仍匹配本次候选版本时尝试换回，并核对换回的候选文件。冲突返回失败，保留现场。恢复未确认时按诊断核查两个路径，不要直接重试。

目录锁只约束协作写入者。交换到恢复之间可能短暂读到候选版本。目标再次变化时不强行回写，绕过锁的持续写入或进程中断仍需人工核查。

## 跨会话恢复

仅在需要跨会话自动恢复或多工作区时，由持有 SDD_TOKEN 的负责人调用[恢复工具](../../scripts/lib/recovery/baseline.py)。仍以工单为唯一进度来源。没有 execution.yaml 时无需补建。存在时每条基线须声明整数 format_version: 1，写入时一并签名。读写均只支持这一版，任一记录版本未知、损坏或缺失时，停止调度、恢复和归档，保留原件供人工核实，仅在明确授权迁移且复验通过后继续。

1. 在认领时用完整提交号作为 base，独立 worktree 指定实施分支。核实自建资源来源，把基线验证结果放在 Feature 的 evidence/ 下。认领后、动工前运行 `baseline FEATURE ISSUE --workspace 实施根目录 --evidence evidence/base.txt`。两个工作区须同仓、干净、位于同一起点。已有修改先保留并另行隔离。工具按认领签名向 execution.yaml 追加一次签名基线，绑定实施者、工作区、分支、起点、要求摘要及证据路径和摘要。建立基线前逐份确认当前 Spec 材料归属。新签名的 documents 记录 spec.md、design.md、state.yaml 和旧 plan.md 的缺席状态或 inode、纳秒修改时间和 SHA-256。恢复时同内容外改也保留现场。旧签名按原字段验证，缺少 documents 时若有可选材料，先人工核验。state.yaml 只提供线索，不能代替工单、授权或验收证据。
2. 换会话先运行 status，再运行 `recover FEATURE ISSUE`。默认 hold。通过原执行平台核对该次认领的实施者确已退出后，才可加 `--exited-worker NAME`。此参数是编排者对退出事实的声明，工具无法探测远程进程。超时、失联或同名均不构成依据。
3. preserve 时保留修改和 Git 操作现场。reassign 仅在 claimed 且双方仍在干净起点时建议另行释放。先复核未纳入 Git 的忽略文件、外部资源及实际提交历史，确认无损后按原更新流程办理。
4. integrate 表示实施提交尚非集成提交的祖先，从接收继续，复核本次授权、原认领、工作树、提交和该提交的局部验证证据，再审查差异和集成历史。基线证据只证明起点。已有票内证据时，版本须匹配实施 HEAD、工作树须为 clean，且通过该票局部验收检查，否则 preserve。尚未写入票内证据时，integrate 仅提示进入人工接收检查，不证明验证通过。不得重复实施或回退独立票。仅适用于保留祖先关系的合并。变基、压缩合并、拣选或归属不明时停下人工核查。verify 表示已包含实施提交，按[验收契约](acceptance.md)补齐证据或当前上下文。以集成 HEAD 完整提交号和 clean 复核通过后，writeback 仅补工单更新。单票认领还须通过最终两轴验收，缺项时只建议 verify。已绑定的外置证据若丢失、漂移或无法核实，保留现场。

recover 不调用实施、合并、重置或状态更新。所有建议仅对本次快照有效，执行前复查活性、摘要、工作区和提交。任何冲突均停止，保留现场。

## 释放与历史核查

快速实现与普通单票中断后默认人工核实。没有增强记录时，释放不创建执行文件。仅含 base 且只声明格式版本的旧占位项原样保留，可继续人工流程，不能作为增强恢复依据。check 和 status 不加载写入、恢复或归档模块。

显式 release 和 single-update 自动释放共用以下步骤。

1. 持有两把锁，核实当前凭据、两份占用和工单图，确认没有 claimed 或 implemented。用当前凭据逐条验证本次基线签名，复核每份基线证据和工单 Evidence 中 references 的路径与 SHA-256。旧版签名基线可由原持有人核验，缺少票号时保留原字段，不推测对应工单。
2. 在同一个 execution.yaml 中原子替换本次记录。顶层活动项以认领签名为键，新基线含票号。历史项以 sealed- 加占用记录摘要为键，同名 run 分开保存。每项保留整数 format_version 1、run、started_at、baselines、references、封存签名和内容摘要。历史不保存 Token。保留已引用的证据原件，新证据使用新路径。
3. 复核封存结果再清空占用。封存前失败保留原记录。封存后中断且占用仍一致时，原持有人核查工单、现场和证据后用原凭据重试 release，工具复验本次封存签名，不重复封存。单票可能已完成状态更新，先复读原件。两份占用不一致、交换残留不明或凭据遗失时停止，人工核查，禁止自动接管。

新实例须重新认领并建立自己的基线。历史摘要只能发现内容变化，无法证明来源或防止整份文件被替换、删除。不得用历史记录授权写入、证明执行者已退出或代替验收。来源不明、旧签名未封存、历史摘要不符、证据漂移或归属冲突时保留现场，由负责人核查。归档须取得实施授权之外的许可，可纳入[本地收尾](finish.md)统一确认，默认只预检，显式 --apply 才移动，仍须核实实际验收及历史材料。

检查工作区时，工具同时枚举 Git 忽略的 .sdd 材料，不改忽略规则。建立基线和安全重分配时，所有任务均可按[临时证据清理](finish.md#临时证据清理)豁免逐份核实归属和内容的未跟踪阶段记录。该豁免不授予删除权。除此之外，仅放行未跟踪的集成工作区占用记录和仓库根 .sdd/ 下当前 Feature 已核实的材料，包括 .sdd-owner、spec.md、design.md、state.yaml、旧 plan.md、通过工单图检查的工单、已核实的 execution.yaml、基线证据、签名或历史摘要绑定的证据及工单明确引用且路径和摘要已核实的外置材料。无关票旧的内联结论不阻断恢复。其他 Feature 的正式材料、未引用的正式证据、未知文件和已跟踪或已暂存的变更仍阻止建立基线或安全重分配。

## 批次建议

从技能根按[动态排程](../capabilities/orchestration.md)运行。两个命令只读，标准输入均为 JSON。现场模式每次重读工单图，输入只传 active、candidates 和可选的 serial_safe。N 为扣除在途执行者后的剩余名额，零名额返回空批。独立准备两次最新输入。

现场图有 claimed 或 implemented 票时，active 必须按票号列全在途资源，如 `{"01":["db"],"02":["src"]}`。使用 --preflight 时每个值改为单票的原声明对象。缺票、空声明或匿名数组均拒派。无在途票或离线回放仍可用下表数组。

- 预览用 `python -B scripts/sdd.py schedule FEATURE --limit N`。
- 派工复核用 `python -B scripts/sdd.py dispatch FEATURE --limit N`。同仓试点两次都加 --preflight。
- 静态推演用 `python -B scripts/sdd.py schedule --limit N`，输入 tickets 数组（每项含 id 和 blocked_by）的对象，可附 suggestions。N 为每轮正容量。rounds 不授予派工权。
- 离线回放省略 FEATURE，资源输入另传 ready 和完整 dependencies 映射，复用现场排序。仅兼容旧资源输入时可省略 dependencies，沿用 ready 顺序。用 `python -B scripts/sdd.py dispatch` 运行下例，不传上限时检查全部候选。available、未知或重复字段均报错。

```json
{"ready":["01","02"],"active":[],"candidates":{"01":["/work/a","db"],"02":["/work/b","db"]},"serial_safe":false}
```

| 字段 | 要求 |
| --- | --- |
| ready | 无重复票号数组 |
| active | 所有在用资源键数组 |
| candidates | 逐票列出工作区、文件和共享测试资源的非空键数组。隔离失败或必须串行时显式填 null。 |
| serial_safe | 仅确认独占且能保护原修改时设为 true。 |

编号和资源键须为无首尾空白的非空字符串。同键互斥。出现 null 时停止新增并行写入，等在途写入结束。退出 1 时整批停派并报告错误，退出 0 的 batch 仅为建议，空批等待。每票分配前复核资源并独占登记。

### 同仓试点（默认关闭）

按[验收契约](acceptance.md)获准启用后，在登记的独立集成工作树集成和验收。未启用时沿用不带 --preflight 的命令及外置工单、跨仓规则。

派工前、认领前运行 `python -B scripts/sdd.py dispatch FEATURE --limit N --preflight`。下例为省略 FEATURE 的离线回放，现场使用时去掉 ready。标准输入中 active 列全在途票的原声明，candidates 按票声明资源。替换示例中的工作树绝对路径和完整提交号。writes 相对各树根，可另报 shared（绝对路径数组）、databases（稳定标识数组）、ports（整数数组）。

~~~json
{"ready":["01"],"active":[{"workspace":"/work/b","writes":["docs"]}],"candidates":{"01":{"workspace":"/work/a","writes":["schema"]}}}
~~~

冲突票串行，范围未知不得并行，预检失败停派。只认领复核通过的 batch 内票。认领时协调者在实施者写权之外逐票独立保管 APPROVAL.json，记录已验起点和原声明。不得从回传内容生成或替换批准文件。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]}}
~~~

转 implemented 前，由协调者指定该票原文件运行 `python -B scripts/sdd.py dispatch --accept APPROVAL.json`。标准输入重复原字段并附实施提交。

~~~json
{"base":"<BASE>","declaration":{"workspace":"/work/a","writes":["schema"]},"candidate":"<CANDIDATE>"}
~~~

接收校验失败立即停止接收，暂停相关集成，保留差异和原认领，不得降级到默认模式、扩大授权或回主工作树验收。

## 凭据遗失后的异常释放

仅在无法正常释放时查[异常释放的条件和预检](execution-recovery.md#凭据遗失后的异常释放)。
