# SDD 调度权与工单写入

编排者独占 Feature 调度权和指定集成工作区的写入权。实施者只读同一份[权威工单](ticket.md)，由编排者维护状态。工作区参数使用真实可写根目录，别名解析到同一路径。工具按目录互斥，不能证明嵌套目录、不同挂载或外部工具已隔离。无法确认隔离时串行执行。

## 命令

使用 [sdd.py](../scripts/sdd.py)，各命令支持 `--root`。成功退出 0 并返回 JSON，运行冲突退出 1 并返回 errors。参数错误由 argparse 报告。

1. `acquire FEATURE --run RUN --workspace DIR` 原子竞争调度权。仅成功方收到随机 token。保密保存，后续写命令仅在编排者子进程环境传入 SDD_TOKEN。不要写入工单、日志或委派上下文。run 和 worker 是标识，不能替代凭据。
2. `claim FEATURE ISSUE --worker NAME --base REV [--branch BRANCH]` 只接受全图检查通过且 ready 的工单。记录执行实例、实施者、UTC 开始时间、基线、集成工作区、可选分支和认领签名。签名绑定票号和认领字段。
3. `update FEATURE ISSUE --worker NAME --from OLD --to NEW --mtime-ns NS --sha256 HASH` 使用认领或上次更新返回的 status、mtime_ns 和 sha256。已有工单须先核实原文再取纳秒时间及文件字节摘要。活动认领必须匹配实施者和执行实例。转 blocked 须传 `--reason` 和 `--unblock-when`。安全释放、解除阻塞或重开回 pending 须传 `--reason`。推进至 implemented 或 resolved 要求前置均已解决。两条 resolved 路径均经 [require_acceptance](../tools/ownership.py) 检查。
4. `release FEATURE` 仅允许当前凭据持有者在无 claimed 或 implemented 工单时执行。再次 acquire 产生新凭据，旧凭据失效。进程退出、超时、同名 run 均不转移所有权。

## 写入与恢复边界

本地文件系统须支持目录 flock、同目录原子交换和排他创建。macOS 使用 renamex_np，Linux 使用 renameat2，接口或文件系统不支持时停止写入。Feature 下的 .sdd-owner 与集成工作区下的 .sdd-writer 保存同一占用记录，只存凭据摘要，释放后内容为 null。两把锁内串行更新，第二次写入出现 I/O 错误时核对现场再回滚首份记录。跨目录写入没有崩溃事务保证。记录缺失或不一致、凭据丢失时停止并核实现场，禁止按超时接管。

写票前后核对两份占用记录和工单图的文件标识、纳秒修改时间和 SHA-256。保留正文原始字节和无关 YAML 字段值，头部排版和注释可能变化。

临时文件同步后，首次发布采用排他创建。更新已有文件时原子交换两个路径，再按写前快照校验换出的原件，复核新文件后才清理原件。若换出的原件不符，仅在目标仍匹配本次候选版本时尝试换回，并核对换回的候选文件。冲突返回失败，保留现场。恢复未确认时按诊断核查两个路径，不要直接重试。

目录锁只约束协作写入者。交换到恢复之间可能短暂读到候选版本。目标再次变化时不强行回写，绕过锁的持续写入或进程中断仍需人工核查。

## 跨会话恢复

仅在需要跨会话或跨工作区时，由持有 SDD_TOKEN 的编排者调用[恢复工具](../tools/recovery.py)。仍以工单为唯一进度来源。

1. 在认领时用完整提交号作为 base，独立 worktree 指定实施分支。核实自建资源来源，把基线验证结果放在 Feature 的 evidence/ 下。认领后、动工前运行 `baseline FEATURE ISSUE --workspace 实施根目录 --evidence evidence/base.txt`。两个工作区须同仓、干净、位于同一起点。已有修改先保留并另行隔离。工具按认领签名向 execution.yaml 追加一次签名基线，绑定实施者、工作区、分支、起点、要求摘要及证据路径和摘要。
2. 换会话先运行 check，再运行 `recover FEATURE ISSUE`。默认 hold。通过原执行平台核对该次认领的实施者确已退出后，才可加 `--exited-worker NAME`。此参数是编排者对退出事实的声明，工具无法探测远程进程。超时、失联或同名均不构成依据。
3. preserve 时保留修改和 Git 操作现场。reassign 仅在 claimed 且双方仍在干净起点时建议另行释放。先复核未纳入 Git 的忽略文件、外部资源及实际提交历史，确认无损后按原更新流程办理。
4. integrate 表示实施提交尚非集成提交的祖先，先审查差异和集成历史。仅适用于保留祖先关系的合并。变基、压缩合并、拣选或归属不明时停下人工核查。verify 表示已包含实施提交，按[验收契约](acceptance.md)补齐证据或当前上下文。以集成 HEAD 完整提交号和 clean 复核通过后，writeback 仅补工单更新。

recover 不调用实施、合并、重置或状态更新。所有建议仅对本次快照有效，执行前复查活性、摘要、工作区和提交。任何冲突均停止，保留现场。

检查工作区时，仅放行未跟踪的集成工作区占用记录和仓库根 `.sdd/` 下当前 Feature 的已核实材料。包括 `.sdd-owner`、`spec.md`、`plan.md`、通过工单图检查的工单、本次基线明确引用的证据。非空 `execution.yaml` 及其引用的各工单基线证据，须逐条通过当前凭据验签、证据路径校验和 SHA-256 比对才放行。release 后重新 acquire 会轮换凭据，旧记录无法验签时保留现场，阻止建立新基线或安全重分配，须人工核查。其他 Feature、未引用的证据、未知文件和已跟踪或已暂存的变更仍阻止建立基线或安全重分配。工具不改 Git 忽略配置。
