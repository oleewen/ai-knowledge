# 交付与归档

主协调者按[验收契约](../contracts/acceptance.md)分别报告验收和交付状态。进度与原票矛盾时复核原件。曾发布的票缺失即停。无票也要有正向验证依据，无活动产物直接交付，不创建空目录。只有项目共识稿时没有活动任务。

1. 核实版本、实际差异、[正式影响分析](impact-analysis.md)、必检和写权释放。独立交付请求缺前置时报告缺口即停。按[操作契约](../contracts/finish.md)一次确认清单，无资源免确认。拒绝时保留现场和记录。
2. 逐项核验并[记录](../contracts/evidence.md#交付补录)。合并后按差异补审补验。中断先按[恢复顺序](../contracts/finish.md#中断恢复)查证，已生效项只补录。无资源或全部适用操作核实成功后，记录 stage=delivery、result=completed，复读后仅清理本任务临时证据。清理失败单列遗留路径和原因，交付仍成功。
3. 交回最终版本、验证依据、已执行和跳过项、遗留风险、未验范围及耗时摘要。ToSpec 另按[收尾预设](../tospec/finish.md)核对交接条件。

## 耗时摘要

从技能根运行 `python -B scripts/sdd.py timing summary "$FEATURE"`，归档后仍用原活动绝对路径。跨工作区、临时证据和无产物任务从开始就共用 SDD_TIMING_RUN 和同一计时库。无目录时用原工作区路径作查询参数并保留该运行标识。每个逻辑调用单独设置 SDD_TIMING_EVENT，同一调用重试复用，新一轮换值。

快速实现只记基础起止，不补建工单或报告。若无自动事件，在实施开始和结束分别运行 `python -B scripts/sdd.py timing start "$SDD_TIMING_DB" "$SDD_TIMING_RUN" - implement 1 "$BASE"` 和同参数的 ok、failed 或 interrupted 命令。BASE 用同一完整起点提交，无版本时用 40 个零。多票按[计时说明](../../scripts/lib/timing.py)在实际派工、复用、等待、测试和返工边界补记自动事件未覆盖的区间。关键路径只标已核实的区段。

交付用一行给出总历时、执行覆盖、确认等待、未知间隔与未完成数。缺失标未知，统计失败注明不可用，继续按原验证结果交付或阻断。摘要不替代验收，不触发复盘。
