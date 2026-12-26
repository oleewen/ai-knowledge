# 从行为到工单

1. 每次处理一个活动 Feature。按[定位契约](../../../modules/core/engineering/sdd/contracts/workspace.md)确认路径。读取已有票和对话、grilling 决定、to-spec 交接或正式 SDX 原文。材料充分可直接拆票。逐条保留来源标识、版本、位置、适用约束、行为编号、确认依据、公开接口、盲区及延期项。
2. 小目标用单票。其他目标沿用户操作纵向切片，每票能独立演示输入、动作和结果，包含必要测试。大迁移先扩展兼容新旧接口，各批切换依赖扩展，收缩依赖全部批次并核实旧调用清零，最后验证集成与回退。各批无法独立通过时列明集成分支和最终验证点。
3. 逐票区分真实前置 blocked_by 和临时互斥 exclusive。将实际写入范围、共享测试环境、互斥资源及共享规则的唯一责任票写入 Outcome 的协调段。消费方引用责任票，依赖其交付才连边。组合行为、跨系统契约、迁移回退或独立安装有独立验收目标时设 verification 票并关联所有必要前置。
4. 双向核对「来源与行为 → 责任票 → 验收条件与接口」。逐项找遗漏、重复、冲突和无来源的票。展示编号、标题、交付结果、阻塞边、互斥、责任人、验证目标、缺口及延期依据。请用户确认粒度、合拆和边，按[门禁](gates.md)处理回复。
5. 获批后才可新建明确指定的活动目录。仅当图无法表达阶段切换、迁移阈值或回退策略时，按批准范围另写 plan.md，记录切换条件、回退动作和责任人，不复制状态或验收清单。

## 预览与发布

从技能目录调用，FEATURE 为已存在的活动目录绝对路径。全新目标获批前直接在对话展示。标准输入传 JSON 数组，每项按[共享模板](../../../modules/core/engineering/sdd/templates/ticket.md)提供以下字段。

```json
[{"id":"01","slug":"cancel","title":"取消订单","type":"task","blocked_by":[],"outcome":"客户可取消待付款订单","criteria":["B1 DELETE /orders/7 返回 204"],"verification":"查询订单状态为已取消"}]
```

```bash
python -B scripts/publish.py "$FEATURE"
```

从 01 起分配未使用的数字字符串，补票从最大编号后追加，保留旧 ID。若需调整旧票前置，另走需求变更流程。脚本只接收新增票。将本轮获批的同一输入加参数 `--approved` 执行。脚本在临时副本合图检查，通过后逐票新建并调用下列命令复核。

```bash
python -B ../../modules/core/engineering/sdd/scripts/sdd.py check "$FEATURE" --root "$(dirname "$FEATURE")"
```

比对实际文件、dependencies、ready、waiting 和批准表，回读正文核对覆盖与接口，报告路径、图和未覆盖范围。检查通过仅证明结构有效。
