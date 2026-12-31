---
type: Documentation
title: application（mode=c · central）
---
# application（mode=c · central）

## 维护主线

```text
agent/modules/knowledge（治理 / 命名）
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

## 旧身份迁移清单

以下用[九类样例](INDEX-GUIDE.md#33-维护边界)演练只读预览，不表示发生过迁移。先核对来源版本、库、旧身份与宿主证据。身份迁移的确认、影响与回退规则见[治理规则](../agent/modules/knowledge/ontology/model/contracts/governance.md#身份迁移与删除)。

| 旧库输入 | 候选映射与核验 | 影响与阻塞 |
| --- | --- | --- |
| 应用 AC-EXAMPLE | 系统保留 AC-EXAMPLE 的能力条款，执行部分另核 APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE | 查能力回执、入口和实际读写。仅凭同名不能拆分 |
| 裸 API-EXAMPLE | 由 MS 归属和入口声明确认 APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE | 核对 AS 反向引用、台账与消费者。替换主要 AS 不改入口身份，宿主多解则停止 |
| 系统 DE-EXAMPLE、VO-MONEY、DMS-LIMIT | 核实实现责任后在应用库保留各自局部 ID，AB 仍归系统 AGG | 查原聚合、行为和属性引用。跨聚合 VO 不虚构唯一归属，无法表达时阻塞工具切换 |

1. 预览列出新旧库与完整身份、入边、章节、索引、派生事实和依赖登记。未接入仓、不可见调用方和缺失历史均列盲区，不能宣布迁移完成。
2. 逐仓留存原提交、路径、文件摘要与联邦登记，核实可恢复后再单独申请授权。禁止批量替换前缀、长期双写和改写历史快照。
3. 复验失败先停止受影响写入，核对并发差异，再按原提交恢复授权范围与登记，重建索引并复查原身份、入边及摘要。退役 ID 不复用。

## 主线目录

| 主线 | 目录 | 内容 |
|------|------|------|
| 本层设计入口 | [DESIGN.md](DESIGN.md) | 契约短表 + 治理引用；语义 SSOT → [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md) |
| 治理基线 | [agent/modules/knowledge](../agent/modules/knowledge/README.md) | 术语、原则、命名、ADR |
| 知识基线 | [knowledge](knowledge/README.md) | 五视角与实现级实体 |
| 变更溯源 | git | 变更溯源 git |
