# docs-distill 验收清单

勾选壳；细则外链各 SSOT。

共享受众维 A/B/C/E：[modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。

## 本技能受众差额

| 目标读者 | 宜写 | 宜弱化 |
| --- | --- | --- |
| 系统 overview | 业务能力、系统边界、架构与可核对约束 | 下层类名、内部接口、实现路径、未合并草稿 |
| 解决方案 overview | 交付范围、系统组合、数据主权、技术取舍 | 来源脚注堆链；声称写入 `DISTILL-LOG` |
| 公司 overview | 组织能力、产品线、技术/数据治理 | 同上 |

反例：把 `OrderValidator` 方法与调用顺序搬入系统 overview → 提炼已核实的订单校验能力、责任边界与约束。

## 写前

- [ ] `DOC_DIR`、知识层、`--name`、写入模式和单一目标已收口
- [ ] 槽位已挂载、非空，根有 `README.md`
- [ ] 目标职责、源职责、表行粒度、跨层收束均有落盘契约依据
- [ ] 职责/粒度摘要已出示；正式写入已有有效授权，只读预览未扩为写入
- [ ] `facts.conflict_check` 为 `PASS`；HARD/SEMANTIC/POSSIBLE 冲突与快照变化均未写入

## 生成

- [ ] 模式为全量；未使用 `--since`；未写 `DISTILL-LOG`
- [ ] 目标文件名和标题均已替换 `{NAME}`
- [ ] 目标层全部表行已处理；无命中写 `—`
- [ ] 第三列只保留 delta；覆盖与删除证据符合 [overview-spec](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义)，全量写入符合 [federation-spec](federation-spec.md)
- [ ] 无 OpenAPI 全文、整段 DDL、槽位原文或来源脚注堆链

## 烤干

- [ ] 共享受众 A/B/C/E 已过
- [ ] 导航或视角 README 受影响时已评估是否需同步
- [ ] 当前单元已收敛，并停等用户动作
