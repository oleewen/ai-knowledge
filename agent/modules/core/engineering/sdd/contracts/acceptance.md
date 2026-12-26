# SDD 验收与完成

按[工单契约](ticket.md)逐项核实。负责人保留原输入、预期与实际输出，核实工程规范和当前批准行为。关键规则、边界、跨票行为及已知反例各写独立结果，注明用例名和证据位置。已复现的失败即使未进入套件也要登记。工具只检查结构和一致性，无法判断文本是否属实。

## 记录

每票在唯一的二级 Evidence 章节填入[模板](../templates/acceptance.md)中的一个 yaml 围栏。Acceptance Criteria 每个非空行写一条 `- [x] 条件`，实际通过才勾选。results 按条件顺序逐条写非空字符串。单票可内联最终结论。多票必须在 Feature 的 `evidence/acceptance.md` 填写统一报告，单票有该文件时也以它为准。统一报告按工单文件名排序，每票一项结果，写明编号和组合复验情况。

- version 记录提交或可识别变更集，dirty 填 clean 或相关暂存、未暂存和未跟踪内容的摘要。environment 写运行环境及依赖版本，commands 写实际命令或操作，inputs 写输入，limitations 写未覆盖范围，无缺口明确写「无」。verdict 通过才填 pass。
- 非最终工单可省略两轴字段，若填写则必须通过。最终记录还需 scope 写当前范围，standards 和 behavior 分别通过才填 pass，审查依据写入结果或引用。无持久任务直接报告。
- references 将相对 Feature 的 `evidence/` 下文件路径映射到文件字节的 SHA-256 小写十六进制，拒绝越界、符号链接、空白及漂移。无外置材料填空映射。
- baseline 和 failures 分别记录基线和当前所有失败。键为稳定用例名，值为 inside、outside 或 unknown。仅基线同名且两次均为 outside 的历史问题可按项目门禁保留，原因未知不得宣称无回归。其他失败阻断。用户明确接受时按用例写 `exceptions: {rename: {scope: "仅预览", authorization: "用户决定 4"}}`，负责人核实适用范围与授权原文。
- 例子中沿用 PD-SALE 旧清单，依次预览原件、改为 PL-SALE、恢复原件，期望退出码 0、1、0，逐次核对源文件内容与修改时间。改名仍成功须写 `failures: {rename: inside}`，保留输入并交责任票修复。

## 实施边界与旧记录

进入实施后，`spec.md`、`plan.md` 只作规划背景。两者变化不影响单票或统一验收，也不改变已完成状态。仍须独立核实正式约束。

旧版包含规划文件的摘要不能自动迁移。已有旧认领须按[工单契约](ticket.md)安全重新确认。旧证据和统一报告须对照当前工单、依赖、正式约束与候选版本重新核实，复验受影响项后据实重记，禁止只替换摘要。

## 只读接口

从模块根导入 [tools.acceptance](../tools/acceptance.py)。feature 为活动目录绝对 Path。当前验证者从实际候选版本独立取得 version、dirty、environment、commands 四个字符串，作为 context 字典传入，命令行用环境变量 SDD_ACCEPTANCE_CONTEXT 传同字段 JSON 对象。不得从旧报告反填。工具不自行探测 Git 或运行验证命令。缺失或不一致时重新评估影响，复验受影响部分和最终必要检查。

1. 每票 requirements 填 `requirements_digest(feature, issue)`，issue 为编号。摘要覆盖本票及递归前置票的类型、依赖、重开标识和除 Evidence 外的正文，忽略验收勾选。有效决定和正式约束写入受影响工单。更新前用 `acceptance_errors(feature, issue, context=context)` 检查拟完成票的落盘证据，空列表才通过，生命周期和归属另查。
2. 统一报告 requirements 填 `requirements_digest(feature)`，同时绑定所有票的证据。各票可在不同版本验证，负责人须核实与最终版本的等效性并在统一报告逐票说明。归档前用 `acceptance_errors(feature, context=context)` 检查全图、每票和最终记录，另查认领、冲突和引用。
3. check 和 status 的 ok 表示读取与图检查结果。state 从空集 draft、全待办 ready、可推进 implementing、无法推进或图错误 blocked 推导，blocked 字段单列障碍。全 resolved 时按 acceptance_errors 区分 verifying 与 completed。显式读取根下 archive 中的 Feature 得到 archived，仅说明位置。完成后保留活动目录，合入、发布和归档均需另行授权。

## 归档

运行 `python -B scripts/sdd.py archive <Feature路径> [--root <工作区根>] [--dry-run | --apply]`。脚本路径相对模块目录，默认工作区根为当前目录下的 `.sdd/`。

默认或指定 `--dry-run` 时只预检，成功返回 `state=completed` 和目标路径 `target`。获得归档授权后使用 `--apply`，重新检查验收记录、活跃调度者、目标冲突和引用。通过后将整个目录移至工作区根下的 `archive/<原目录名>`，复核材料和引用，成功返回 `state=archived`。
