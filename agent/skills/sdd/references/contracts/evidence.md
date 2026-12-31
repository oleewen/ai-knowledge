# 验收证据的有效性

内部校验代码位于 [scripts/lib/evidence_core](../../scripts/lib/evidence_core/requirements.py)。任务报告与外置材料仍存放在活动目录的 `evidence/` 下。

按[验收契约](acceptance.md)选材料。主 Agent 独立取得现场，核对完整版本、工作区差异、需求摘要、输入、环境、命令、覆盖范围与逐项实测。工具不代执行，也无法从材料缺失推断从未发票。

## 复用和失效

- 复用时声明 reuse 为真。工程明确允许才在现场传 reuse_allowed 真值，并传 inputs、scope、results，与记录逐项比对。环境、命令、输入、范围、结果或引用不符时停止复用。局部改动补验受影响项，影响不明时扩大验证。
- 联合报告逐票绑定票内证据。版本、差异摘要、环境不同须逐票提供 equivalence，说明为何仍覆盖最终行为。主 Agent 复核依据，不能用说明替代必要复验。
- 强制同轮同输入时在现场声明 same_round 为真，现场、每票及报告都写 round_id 和 inputs，版本、工作区差异和环境也须一致。任何记录声明该要求都适用于整组。缺项或混轮阻断，等效说明不能豁免。
- 合并或修复后核实最终版本，按差异补审补验。关键缺口、高风险发现、必要命令未运行或无法证明等效时不得通过。

## 补录和清理

中断后核实原始输入、执行记录、版本与归属，再补录可追溯事实。保留失败、限制与旧依据，不能用新摘要覆盖旧结论。已归档而记录不足时先核实，不重放交付。仅在确认交付成功且获得授权后，按[收尾契约](finish.md)清理本任务临时证据，保留正式报告、票内证据和引用材料。遗留项单列。

## 任务临时证据

SDD 指向技能根，PWD 为目标项目根。

仅 ToSpec 使用。原始协调者在原始工作区根运行，SDD 指向技能目录。子 Agent 只回传结果。首次正式执行用 --new 加任务名称（1–80 个文字、数字、下划线或短横线），保存返回的完整 task，跨阶段和会话原样传入 TASK。同名新任务另建，候选不唯一先询问。

```sh
printf '%s\n' '{"stage":"impact","version":"abc","dependencies":{"base":"123"},"result":"passed","basis":["pytest 7 passed"],"body":"回归通过，未发现关键缺口。"}' |
  python -B "$SDD/scripts/sdd.py" evidence-append --workspace "$PWD" --new 交付
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
```

后续追加将 --new 交付换为 --task "$TASK"，仍从标准输入传 JSON。追加默认写入，加 --dry-run 只预览，返回 written 为 false，预览标识不保留。每次在 `.sdd/evidence/<名称-唯一ID>/` 独占新建八位序号 Markdown。并发冲突或写入失败先复读核实，保留现场，禁止覆盖。临时记录不自动提交，不改忽略规则，快速实现不创建规格或工单。

输入严格为示例六字段。stage 取 impact 或 delivery，version 是输入版本，dependencies 为依赖名到版本或摘要的字符串映射，result 为结果文本（分析用 passed、blocked 或 failed），basis 为非空依据文本数组，body 为结论和缺口正文。文本非空。除 body 外写入 YAML 头，另含 task 和从 1 开始的 sequence。读取验证归属、格式与连续次序，records 按次序返回全部记录。读取成功只表示历史可解析，当前依赖及交付条件另核。

接续时先核实任务标识。同名候选无法唯一匹配时先询问，不按时间猜测。活动定位排除 archive。显式查询归档路径只回查完成状态。无规格时结合交付产物、可用 Git 记录和对话核实，证据不足先询问，不新建长期完成标记。

```sh
printf '%s\n' '{"stage":"impact","version":"abc","dependencies":{"base":"123"}}' |
  python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK" --current
```

--current 从标准输入只接收 stage、version 和 dependencies。追加和查询的 JSON 及历史 YAML 各层均拒绝重复字段。协调者按阶段核实输入版本和完整依赖映射，影响分析纳入相关代码摘要，交付检查纳入相关合并目标及版本，排除无关材料。命令保留 records，另返回三项完全匹配且序号最大的记录 latest。无匹配时 latest 为 null，重验受影响项。最新适用结果失败或阻断时不得回退到旧成功记录。ok 仅表示读取成功。若返回 incomplete=true，说明追加时中断，latest 为空。先核实已生效操作，再按原 stage、version、dependencies 补录缺项。尚未完成写入的临时文件须按原文补录，工具核对文件身份和原定内容前缀。文件被替换或无法核实时保留现场，不得删除。若在创建临时文件后、记录文件身份前中断，补录使用新文件名。原临时文件需人工核实，仍会触发洁净检查。

## 交付补录

沿用[任务临时证据](#任务临时证据)的六字段和原 task。正式交付用 stage=delivery，在操作前记录 pending 和清单，逐项核实后追加 progress。依据写明授权范围、动作、操作前后版本或路径与核验结果。中断、失败和拒绝分别用 interrupted、failed、declined。仅整项交付成功写 result=completed。只读预检不写记录。

记录失败先暂停并报告。按[中断恢复](finish.md#中断恢复)核实实际结果。以下示例仅适用于已核实归档为最后一步且缺少成功记录的情况。用实际输入和依据替换示例值。

```sh
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
printf '%s\n' '{"stage":"delivery","version":"abc","dependencies":{"archive":".sdd/archive/spec-demo"},"result":"completed","basis":["批准清单已逐项核对，原目录已移走，目标材料一致，status 为 archived"],"body":"补录归档，全部交付操作已核实。"}' |
  python -B "$SDD/scripts/sdd.py" evidence-append --workspace "$PWD" --task "$TASK"
python -B "$SDD/scripts/sdd.py" evidence-read --workspace "$PWD" --task "$TASK"
```

补录只追加缺失的事实。若复读发现已写入，直接核对该条，不重复追加。尚有待办时补录进度，不能标记完成。

## 临时证据清理

仅 ToSpec 的原始协调者在核实全部交付操作成功并复读最终记录后自动执行。无资源的无票任务同样适用，无须另行确认。中断、拒绝、交付失败或补录未完成时保留现场。

```sh
python -B "$SDD/scripts/sdd.py" evidence-cleanup --workspace "$PWD" --task "$TASK"
```

正式追加时工具将每个任务的回执保存在 `.sdd/evidence` 目录的扩展属性中，绑定任务路径、目录及文件身份、修改时间和内容摘要。无需手动保存。文件系统须支持目录扩展属性及目录锁。属性缺失、超限或归属冲突时停止相关操作，禁止从待删文件重建回执。

清理先核对回执与最后一条 delivery / completed 记录，再从最早一条开始逐份隔离、复核并移除。仅清空后移除本任务目录。移除目录前保存最终清理回执，移除后再释放回执。若此时中断，仍用原任务标识重试，工具核实归属后只执行剩余清理。preserved 列出保留的未知项。失败时核对 remaining 和 errors，若已有交付成功依据，报告交付成功及遗留路径。排除故障后用原 TASK 重跑上方命令，只处理剩余项，不重做合并或归档。隔离项恢复冲突时保留两处内容，先人工核实。
