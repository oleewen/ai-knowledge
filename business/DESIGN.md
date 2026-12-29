---
type: Design Document
title: 业务知识库设计
version: 2026.12.10
---
# 业务知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，新发布采用 `yyyy.MMdd.N`，当日流水从 1 递增，历史版本保留原值。维护者授权后由 `kb-publish` 发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

每个业务库对应一个 BS，每个 BS 最多建一个逻辑业务库。业务层解释人工与数字化运作，维护产品线 PL，不定义 PD 或软件实现。

## 阅读顺序

1. [README.md](README.md) — 定位  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角

入口：`README.md` · `INDEX-GUIDE.md` · `knowledge-links.yaml`（装机后）

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 维护[五视角与证据](#五视角与证据)中的本层主定义，`overview/` 独立存放整理中的材料 |
| `solutions/` | `/sdx-solution` 写 `SOLUTION-*.md`（七章解决方案分析），覆盖业务目标、产品服务边界、跨系统协作与方案级交付计划。保留 solutions/；无 analysis/features/requirements，系统需求与实现详设由下游承接 |
| `adr/` | 业务层决策 + `CONTEXT.md` |
| `system-slots/system-{NAME}/` | 系统联邦槽位（软链） |
| `knowledge-links.yaml` | parent 一条，为企业；child 为系统；键均为 `name` / `label`，不写层前缀 |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDX 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdx-与-knowledge_type)。

## 五视角与证据

按[四层设计](../DESIGN.md#2-四层五视角与知识载体)划分责任。表中主题不增加实体类型。不适用须写明依据，证据不足标待核实。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | DC、SCN、BP、ACT、RR、BO、BR、BE | BS、BD 或 BSD、EC、BI | 价值阶段到步骤的责任链 | 控制节点可无 ACT |
| 产品 | PL、服务条目 | DC、协作方 PL | 候选产品线与能力重叠 | 规划 PL 可无 PD |
| 应用 | 步骤选用与人工接管要求 | BP 内 ST、RR、PL | 按 PD、SYS 承接反查数字化覆盖 | 纯人工免软件入口 |
| 数据 | 跨对象信息治理要求 | BO 属性及责任人 | 业务字典与共享范围 | 无共享时免共享条款 |
| 技术 | 业务质量要求 | 企业标准、活动起止点 | 按场景汇总时限 | 无时限约束时免时延指标 |

用流程记录、人工签收和角色授权核实交接。已确认漏接的步骤列为流程缺口。

## 同步与门禁

正式建库前按[企业核对项](../enterprise/DESIGN.md#同步与门禁)核实 BS 与授权范围。缺任一前提仅留候选。下级库只认相邻层的唯一治理父库，跨库协作不改变归属或写权限。

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. **kb-link --check / --repair** → 校验/修复 `system-slots/system-{NAME}`
2. 校核 `knowledge/` 与治理约定  
3. **本层接收**：在解决方案侧用 kn-distill 读取系统槽位，写解决方案 overview；再由本层 kn-archive 写章节并回写 overview
4. **进一步上行**：由企业侧读取解决方案槽位，蒸馏到企业 overview，再在企业侧归档
5. 内容更新按各仓 Git 工作流处理；改目录语义先改**本元库模板**再 upgrade

`DOC_DIR` 与知识层均取接收方，参数见 [kn-distill](../agent/skills/kn-distill/SKILL.md)；archive 消费同层 overview，不承担跨层搬运。

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。

## 治理引用

以下为现有治理和工具入口。与目标分层有差异时按[概要设计](../DESIGN.md#2-四层五视角与知识载体)走查，工具兼容性另验。

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 业务层](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.2 business](../agent/modules/knowledge/instance/contracts/okf.md#102-business) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md) · [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) |
