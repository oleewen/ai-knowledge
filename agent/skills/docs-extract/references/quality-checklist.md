# docs-extract 验收清单

勾选壳；细则外链各 SSOT。检查实际预览、diff 和读取证据。

共享受众维 A/B/C/E：[modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。

## 本技能受众差额

| 宜写 | 宜弱化 |
| --- | --- |
| 与关键词相关的业务事实、可核对摘录 | 无命中空写、臆造 ID/路径 |
| A/U/D 影响面说明（含 dry-run 预览） | 把源文档全文粘进第三列 |
| 会话预览中的来源位置与命中范围 | 第三列中的来源路径、脚注、证据编号或整段实现细节 |

特殊允许：会话命中摘要须列来源文件与段落位置供核对；这些路径不写入第三列。dry-run 也须让维护者看懂新增、保留与冲突。无命中仍改 overview → 禁止；设计文档 API 表整段塞入 → 按相关度提炼业务语义句。

## 范围与依据

- [ ] 参数、当前单元和写前确认符合 [gates.md](gates.md)；未授权范围未扩入
- [ ] 有效附录映射到实际目标章节；候选只来自已确认 sources，目标自身已排除
- [ ] 缺失/不可读/跳过项如实报告；标题、代码与二进制未变成业务事实
- [ ] 已读取行要求与比对正文；无法核实覆盖关系的内容未作为新增落盘
- [ ] `facts.conflict_check` 为 `PASS`；HARD/SEMANTIC/POSSIBLE 冲突或 UNVERIFIED 范围未进入落盘

## 产物

- [ ] delta、覆盖和删除依据符合 [modules/knowledge/instance/contracts/overview.md](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义)；批次写入符合 [extract-spec.md](extract-spec.md)
- [ ] 旧待归档项保留，无命中和无新 delta 的行不变；新旧冲突已确认
- [ ] 正式业务 diff 仅涉本轮第三列；附录、其他列、知识正文及运行日志不变
- [ ] dry-run 为三分区预览，文件不变；失败已如实记录部分状态，安全恢复未覆盖他人编辑
- [ ] 会话预览已列来源位置；第三列无来源路径、脚注或证据编号；引用边界合规

## 收口

- [ ] 共享受众 A/B/C/E 已过；无违例可静默
- [ ] 已烤干并停等当前单元动作；未把自检通过说成用户已确认
