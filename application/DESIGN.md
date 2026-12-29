---
type: Design Document
title: 应用知识库设计
version: 2026.12.10
---
# 应用知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，新发布采用 `yyyy.MMdd.N`，当日流水从 1 递增，历史版本保留原值。维护者授权后由 `kb-publish` 发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

一个应用库围绕一个 APP 核实实现。联邦接入后沿用系统定义的 APP、MS 和 AC，不在本层改写上游要求。

## 阅读顺序

1. [README.md](README.md) — 定位与 mode 路由  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角；字段见 [agent/modules/knowledge/instance/contracts/perspective-meta.md](../agent/modules/knowledge/instance/contracts/perspective-meta.md)  

入口：[README.md](README.md) · [INDEX-GUIDE.md](INDEX-GUIDE.md) · [knowledge-links.yaml](knowledge-links.yaml)

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 维护[五视角与证据](#五视角与证据)中的本层主定义，`overview/` 独立存放整理中的材料 |
| `analysis/` → `srs/` → `requirements/` | 应用 SDX；交付 ∈ `REQUIREMENT-{IDEA-ID}/` |
| `adr/` | 应用层 ADR + `CONTEXT.md` |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

贡献门禁：[knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（与本文分工：治理/贡献 vs 设计入口）。

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ SDX 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdx-与-knowledge_type)。无联邦槽位（槽位在 system）。

## 五视角与证据

按[四层设计](../DESIGN.md#2-四层五视角与知识载体)划分责任。表中主题不增加实体类型。不适用须写明依据，证据不足标待核实。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | DE、VO、DMS | BC、AGG、AB | 从代码定位行为实现 | 无领域服务时免 DMS |
| 产品 | 无独立类型，记录交互实现证据 | FT、UC、SR | 从入口反查受影响功能 | 纯技术处理可无业务 UC |
| 应用 | AS、API | APP、MS、AC | 按调用记录还原入口与主 AS | 内部 AS 可无直接 API |
| 数据 | TBL、PDS | ENT、AC 读写要求 | 由 AS 实际读写还原字段血缘 | 无持久化时免物理表 |
| 技术 | MW、CMP | APP、TC、平台服务条目 | 由运行配置汇总依赖 | 无中间件时免 MW |

按版本和环境核对代码、日志、表结构及配置。实测读写违反 AC 要求时，分别保留现状与要求，记录执行缺口。

## 建设与研发

研发人员和 Agent 从核心路径开始。应用架构师在源码仓维护一个 APP 的逻辑库。单仓多应用分别列目录与共享范围，多仓应用由主仓承载知识，逐仓记录源码范围、主干、已核实提交、符号、时间及未覆盖路径。先验证工程启动条件，再追入口、操作与关键依赖，最后补齐研发约束和[系统条款](../system/DESIGN.md#取消订单条款)。

模块专题以稳定局部标识记录分层、允许依赖、禁用路径和扩展点。仅为有独立维护价值的对象建档。DE 定位行为和不变量，VO 说明值组成、计算与复用，跨对象判断按需记录 DMS 的输入输出。API 记录认证、兼容和失败契约，默认关联唯一主要 AS，条件分发列各目标和未匹配处理，简单入口有据豁免。AS 解释事务和执行机制。API、AS 身份均含 APP 和 MS。TBL 与 PDS 分别记录约束和访问生命周期，CMP 说明复用边界及零至多个 MW 绑定。普通依赖从清单派生。

需求分析先查现行要求与现状。ASD 分工，FSD 描述本次变化，DSD 指向主 FSD 并核对版本、摘要。比如新增客服强制取消时，在接入层单验客服权限，复用取消 AS 的事务和补偿，回归买家越权、重复提交和退款超时。编码、评审和测试可在分支共同检查候选知识与代码，合并后重核主干。获批目标、测试结果、部署版本与运行样本分别留证。持久决定进 ADR，一次性交付材料留在阶段内。

## 六场景走查

以下为设计样例，未核实真实工程。条款号均在[系统取消示例](../system/DESIGN.md#取消订单条款)内解析。

| 场景与输入 | 责任方 | 追溯路径与证据 | 可证明结论 | 缺口或反例 |
| --- | --- | --- | --- | --- |
| 存量首次建设，无父库源码 | 应用架构师 | 本地 APP → MS → 构建配置与启动记录 → 核心 API → AS → 依赖 | 可归档该提交的启动条件及已核实路径 | 同名系统身份不能自动合并，跨库承接待核实 |
| 买家取消订单，已支付与未支付各一笔 | 订单方核对，库存与支付方回执 | UC → 取消 SC → C01 取消 API 与取消 AS 核验本人及状态，查取消记录 → C02 释放 AS 查预占回执 → C03 退款申请 AS 查原请求号 | 未支付按 SR 豁免退款，仍验库存。已支付有受理凭据仅证受理 | 已支付缺回执待核实。超时先查再补偿，重放验证仅受理一次，缺库存回执也不能判整单完成 |
| 退款门槛变化，5000 元降至 3000 元 | 规则方确认生效范围，应用方逐入口复核 | 生效时间与身份 → SR → UC → 买家、客服及消息分发 → AS，比较主干、部署清单和灰度日志 | 假定达到门槛须复核，4000 元在新规命中、旧规未命中。主干已改、生产旧版、灰度命中分报 | 未匹配消息与灰度外流量待核实 |
| 类拆分，主 AS 替换 | 模块负责人 | 前后提交 → 符号映射 → AS 职责与 API 兼容测试 | 仅拆类保留 AS 身份，换主 AS 保留 API 身份 | 职责分拆需记录继承关系，删除代码仅列退役候选 |
| 新增退款原因枚举 | 数据与接口负责人 | ENT 属性 → 表字段与历史空值 → 写入 AS → API 和消息消费者兼容测试 | 仅已测消费者可确认兼容，列出旧值迁移条件 | 不可见订阅方待核实，不能据写入成功判全链兼容 |
| 长期未更新，部分仓缺基线 | 应用维护者 | 分仓比较已核实提交与主干 → 符号、依赖、知识关系 → 五视角复核 | 仅推进已授权且复核完成的范围，纯文档差异不证明配置未变 | 缺基线重建必要范围，来源失联保留最后核实时间，外部配置另验 |

## 五视角二十八问

逐问填写范围、版本、依据、缺口及结论。结论取已覆盖、部分覆盖、待建设、待核实或有据不适用。下表给出核验路径，真实应用各项初始均待核实。

| 编号 | 验收问题 | 核验路径 |
| --- | --- | --- |
| B01 | 核心业务行为有哪些？ | 从取消 UC 追到取消 AS 中的状态判断，事务脚本也可直接定位 |
| B02 | 核心对象的身份、状态和生命周期是什么？ | 按订单号核对 DE 创建、支付、取消与终态 |
| B03 | 适用规则和不变量是什么？ | 对照 SR、AB 与 VO 校验，检查取消后禁止再次扣款的条件 |
| B04 | 校验在哪里执行，哪些入口可能绕过？ | 逐入口定位权限和状态分支，补测绕过买家入口的内部调用 |
| B05 | 行为产生哪些事件和影响？ | 从提交点追到事件、库存释放和退款请求，核对发出条件 |
| P01 | 支撑哪些功能和用例？ | 从 FT、UC 反查取消 API 与适用 SR |
| P02 | 不同角色和调用方如何进入？ | 按买家、客服和渠道分别核对认证与数据范围 |
| P03 | 正常与异常结果是什么？ | 对照成功响应、拒绝码和超时后的查询结果 |
| P04 | 哪些实现共享，条件有何差异？ | 比较共享取消 AS 的调用条件，区分强制取消权限 |
| P05 | 规则变化影响哪些功能和场景？ | 由变更 SR 反查 UC、FT 和各渠道入口 |
| A01 | 模块如何分工？ | 按模块局部标识查接入、编排和存储职责 |
| A02 | 哪些依赖允许或禁止？ | 核对分层依赖，检查接入层是否绕过编排直接写库 |
| A03 | 核心操作如何触发和执行？ | 从 HTTP、RPC、消息或任务追到分发条件及目标 AS |
| A04 | 操作承担哪些 AC 条款？ | 按 APP、MS 和条款号核对 C01 至 C03 的分担范围 |
| A05 | 调用哪些内部服务和外部应用？ | 沿调用点区分内部释放操作和支付系统退款 SC |
| A06 | 事务、异常、重试和补偿如何组织？ | 定位本地提交点、超时查证、重试键和补偿责任 |
| A07 | 新功能应放在哪里，可以复用什么？ | 沿扩展点复用取消编排，为客服单独校验授权 |
| D01 | 实际使用哪些物理结构？ | 由 DDL 核实 TBL，按实际载体核实非表 PDS 与快照 |
| D02 | 如何映射逻辑数据？ | 逐属性比对 ENT、字段转换及跨表投影 |
| D03 | 哪些操作实际读写？ | 从 AS 的查询和写入语句反查实际读写集合 |
| D04 | 如何保障完整性、一致性和访问限制？ | 核对唯一约束、事务、访问控制、脱敏与保留期限 |
| D05 | 字段或结构变化影响哪些消费者？ | 沿退款原因字段查历史值、接口和消息订阅方 |
| T01 | 使用哪些技术架构、框架和运行环境？ | 查构建清单、框架版本及运行镜像 |
| T02 | 如何构建、启动、配置和部署？ | 用锁定版本核对构建命令、必填配置、启动探针与部署清单 |
| T03 | 依赖哪些中间件和组件？ | 由配置来源追到 MW 和 CMP 的实际绑定 |
| T04 | 如何保障可靠性、安全性和可观测性？ | 核对重试上限、鉴权、告警和关联日志 |
| T05 | 关键依赖失效影响哪些能力？ | 从失效 MW 反查直接或经 CMP 依赖的 API、AS 与 AC |
| T06 | 新增实现须遵守哪些工程约束？ | 对照公共规范、本地 ADR、模块禁用路径与回归要求 |

分别报告入口、核心操作、条款、读写、技术依赖、源码、上层映射和时效。分母依次来自路由与订阅清单、操作目录、生效 AC、读写清单、配置绑定、仓库范围、父库分配表和待复核对象清单。逐项公布已核实数、分母来源和不可见范围，未知分母不算百分比。理解实现、指导研发、验证承接三项任务均须指出证据与盲区。

## 同步与门禁

目标流程仅由用户主动发起初始化、增量、定向、全量复核或只读影响分析。查询可查时效，不写入或推进基线。发现差异后逐对象分析，预览新增、修改、定位调整、仅验证、退役、无影响、冲突及缺证。确认后重读来源和目标，发生并发变化时停止受影响写入。仅按本次授权归档，无影响对象不重写，退役 ID 不复用，不改历史快照。按范围报告已核实、有变更待核对、部分核实或无法核实，索引时间不能替代源码提交。人工发起上行，系统接收候选并确认归档，应用不改上层正文。


独立建设可预登记稳定 APP 和至少一个 MS，正式归档已核实本地实现。上层主定义、跨库承接待核对。联邦接入前核实[企业核对项](../enterprise/DESIGN.md#同步与门禁)、系统父库与 APP、MS 身份。优先复用匹配身份。同名冲突先预览新旧映射、受影响引用、盲区和回退依据，停止受影响迁移，保留本地事实。下级库只认相邻层的唯一治理父库，跨库协作不改变归属或写权限。

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. 本库维护文档树与实体 SSOT  
2. 系统侧 kb-link 建应用槽位；检查/修复见 kb-link（本库为下级仓）
3. 本库：`kn-extract` / `kn-archive` 写 `knowledge/overview/{NAME}-overview.md` 与视角 `chapters/`  
4. 上行：各仓 Git 更新 → 检查槽位 → distill（**仅**系统 overview）→ 系统 archive；distill **不**写本库 overview
5. 术语/目录/链接与 README、INDEX-GUIDE、index 一致；跨层无双份主定义  

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。改目录语义先改**本元库模板**再 upgrade。

## 治理引用

以下为现有治理和工具入口。与目标分层有差异时按[概要设计](../DESIGN.md#2-四层五视角与知识载体)走查，工具兼容性另验。

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 应用层](../agent/modules/knowledge/ontology/model/contracts/governance.md#应用层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.4 application](../agent/modules/knowledge/instance/contracts/okf.md#104-application) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（四层 · 5A）· [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [naming-conventions](../agent/modules/knowledge/instance/contracts/identity.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [adr-guidelines](../agent/modules/sdx/decision/contracts/adr.md) |
