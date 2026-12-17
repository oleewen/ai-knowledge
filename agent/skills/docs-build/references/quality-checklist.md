# docs-build 验收清单

勾选壳；细则外链各 SSOT。统一口径：[modules/platform/validation/contracts/quality.md](../../../modules/platform/validation/contracts/quality.md)。工具尚未统一实现，不能仅凭退出码宣称收敛。

共享受众维 A/B/C/E：[modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。

## 本技能受众差额

| 产物 | 宜写 | 宜弱化 |
| --- | --- | --- |
| 实体 `{ID}.md` | 定义、关系、详细说明、可核证据 | SOLUTION 方案长文 |
| 视角 README | 短说明与实体台账链接 | 重抄每个实体定义与关系全文 |
| INDEX 实体导航块 | 层范围和视角入口 | 实体扫描表 |

质检发现 ID 未同步、证据失真或导航错位时先修当前单元；未处理不得宣称烤干收敛。

## 写入与依据

- [ ] 主 INDEX、DOC_DIR、知识层与当前单元已明确；写前确认覆盖实际变更
- [ ] 模板/示例与业务实体已区分；业务事实输入只来自 `{DOC_DIR}/knowledge/**` 已归档内容，未归档 overview 未当作事实
- [ ] 写前授权覆盖实际实体/README/INDEX 路径；knowledge 快照用确认材料/会话预览核对 — [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)
- [ ] `facts.conflict_check` 为 `PASS`；HARD/SEMANTIC/POSSIBLE 冲突均已闭合，knowledge 与目标快照已重读
- [ ] 每个 ID 有已归档 knowledge 依据；达到选定置信度；缺父级或依据不足的候选未落正式实体
- [ ] 只写本层实体；Profile、命名及路径遵各自真源
- [ ] 增量保留有效人工内容；旧 ID 未擅自重命名或删除

## 提取语义

- [ ] 对选定 knowledge 章节检查 Dubbo Provider、HTTP、MQ Consumer、Job；不存在的类型说明未发现，不补造
- [ ] MS 按宿主类聚类；MQ 同一 Consumer 多 Tag 不拆多个 API
- [ ] ENT 按已核实物理表身份去重，不把不同数据源同名表混为一个
- [ ] 关系、证据与知识引用边界正确；范围外反向边列待办；消费方 `PD.uses_to SYS` 的派生 `used_by` 不误判为缺人工回写

## 台账与导航

- [ ] README 行来自实体文件，链接有效；本层无实体时说明，无示例冒充
- [ ] 实体/README 预检通过后才归并；层根 INDEX 中仅更新实体导航块
- [ ] 已运行完整模式结构检查并补核已知缺口；警告与旧规则误报已逐项核实
- [ ] 先判实体再验字段；按完整身份核对唯一性；文件名、字段映射、title/tags/timestamp、H1 与四段正文及逻辑层一致
- [ ] 必需本地引用的目标、锚点与允许范围有效；确定性失败未降为警告

## 章节交接

- [ ] 接单归属与授权已核实，overview 候选未自动当事实；失败未清理原 delta
- [ ] 未把实体新版本直接标为旧章节已采用；章节侧由 archive 接续
- [ ] 直接实体变更已在确认范围定位受影响摘要；有 overview 交 archive，无 overview 交 docs-revise
- [ ] 未越权写章节；交接续写同一 TODO，未提前勾销或宣称全链闭合

## 人工终检

- [ ] 必填关系、合法边、两端至多一的既有 1:1 约束及适用反向关系已核验
- [ ] 跨层 HTTP、外库可读性与目标/关系核实分开报告；不可读未被判为不存在
- [ ] 结构、确定性关系与必需引用分别列状态；事实由写前冲突门禁记录，未执行 ≠ 通过
- [ ] 共享受众维 A/B/C/E 已过；报告变更、校验范围和未闭合项后停等下一动作
