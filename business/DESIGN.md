---
type: Design Document
title: 业务知识库设计
version: 2026.12.10
---
# 业务知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，格式为 `yyyy.MM.dd`。版本由维护者人工发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

`business/`：一个业务解决方案 BS 最多对应一个逻辑业务库，明确业务架构、场景、流程、职责、对象、规则、事件、产品与数字化要求；不写系统、应用实现。本文件 = 层根契约短表 + 引用；语义 SSOT ∈ `agent/modules/knowledge/`。

## 阅读顺序

1. [README.md](README.md) — 定位  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角

入口：`README.md` · `INDEX-GUIDE.md` · `knowledge-links.yaml`（装机后）

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | BSD-L2 / DC / SCN / BP / ACT / RR / BO / BR / BE / PD 首次定义；五视角同构；`overview/{NAME}-overview.md` = 蒸馏缓冲区 |
| `solutions/` | `/sdx-solution` 写 `SOLUTION-*.md`（七章解决方案分析），覆盖业务目标、产品服务边界、跨系统协作与方案级交付计划。保留 solutions/；无 analysis/features/requirements，系统需求与实现详设由下游承接 |
| `adr/` | 业务层决策 + `CONTEXT.md` |
| `system-slots/system-{NAME}/` | 系统联邦槽位（软链） |
| `knowledge-links.yaml` | parent 一条，为企业；child 为系统；键均为 `name` / `label`，不写层前缀 |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

共享系统由 PD 声明消费、消费视图派生，SYS 的唯一治理归属保持不变；见 [消费关系](../agent/modules/knowledge/ontology/model/contracts/relations.md#共享系统消费)。消费定位登记及旧工具兼容边界见 [联邦配置](../agent/modules/knowledge/federation/contracts/federation.md)。

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDD 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdd-与-knowledge_type)。

## 同步与门禁

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. **kb-link --check / --repair** → 校验/修复 `system-slots/system-{NAME}`
2. 校核 `knowledge/` 与治理约定  
3. **本层接收**：在解决方案侧用 kn-distill 读取系统槽位，写解决方案 overview；再由本层 kn-archive 写章节并回写 overview
4. **进一步上行**：由企业侧读取解决方案槽位，蒸馏到企业 overview，再在企业侧归档
5. 内容更新按各仓 Git 工作流处理；改目录语义先改**本元库模板**再 upgrade

`DOC_DIR` 与知识层均取接收方，参数见 [kn-distill](../agent/skills/kn-distill/SKILL.md)；archive 消费同层 overview，不承担跨层搬运。

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。

## 治理引用

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 业务层](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.2 business](../agent/modules/knowledge/instance/contracts/okf.md#102-business) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md) · [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) |
