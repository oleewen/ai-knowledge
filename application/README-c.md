---
type: Documentation
title: application（mode=c · central）
---
# application（mode=c · central）

## 维护主线

```text
agent/semantics（治理 / 命名）
  ├──→ knowledge（五视角 + 实现级实体 SSOT）
```

**落地顺序**：核 [DESIGN.md](DESIGN.md)（→ [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)）→ 补 knowledge ID → git 溯源。

本库：`kn-extract` / `kn-archive` 写 `knowledge/overview/{NAME}-overview.md`。上行：`kb-link` 挂载系统槽位；**kn-distill 只写 system overview**。

## 接入走查

按[联邦接入规则](../agent/modules/knowledge/ontology/model/contracts/governance.md#独立建设与联邦接入)核实前提。若系统与本地的 `APP-ORDER/MS-ORDER` 均负责买家订单且边界一致，复用原身份，保留入口 ID。

若系统同名服务负责采购订单，则停止误连，保留本地买家订单事实。以下仅为预览，不执行替换。

| 检查项 | 预览结果 |
| --- | --- |
| 映射 | `APP-ORDER/MS-ORDER` → 候选 `APP-ORDER/MS-BUYER`，待系统确认 |
| 引用 | 核对该 MS 下 `API-001` 和 `AS-CANCEL` 的完整身份、入口到操作的引用、索引与依赖登记 |
| 盲区 | 消费库不可读，外部引用待核实，不能关闭迁移 |
| 回退依据 | 核验接入前各仓提交可恢复，记录原先无 parent 的状态。迁移失败时恢复受影响文件与登记，再查原入口 |

## 主线目录

| 主线 | 目录 | 内容 |
|------|------|------|
| 本层设计入口 | [DESIGN.md](DESIGN.md) | 契约短表 + 治理引用；语义 SSOT → [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md) |
| 治理基线 | [agent/semantics](../agent/modules/knowledge/README.md) | 术语、原则、命名、ADR |
| 知识基线 | [knowledge](knowledge/README.md) | 五视角与实现级实体 |
| 变更溯源 | git | 变更溯源 git |
