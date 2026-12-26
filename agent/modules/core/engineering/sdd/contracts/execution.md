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
