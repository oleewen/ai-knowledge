---
type: Design Document
title: 系统知识库设计
version: 2026.12.10
---
# 系统知识库设计

## 版本

版本号表示四层知识库的统一内容发布版本，新发布采用 `yyyy.MMdd.N`，当日流水从 1 递增，历史版本保留原值。维护者授权后由 `kb-publish` 发布；发布时，四层 `DESIGN.md` 的 `version` 必须同步为同一值。

一个 SYS 对应一个逻辑系统库。PD 唯一归属 PL，与 SYS 一一对应。系统分配软件责任，不以设计承诺证明应用已经执行。

## 阅读顺序

1. [README.md](README.md) — 定位  
2. 本文 — 本层契约、同步门禁、治理引用  
3. [knowledge/README.md](knowledge/README.md) — 五视角  

入口：[README.md](README.md) · [INDEX-GUIDE.md](INDEX-GUIDE.md) · [application-slots/](application-slots/README.md) · [knowledge-links.yaml](knowledge-links.yaml)

## 本层契约

| 目录 | 职责 |
| --- | --- |
| `knowledge/` | 维护[五视角与证据](#五视角与证据)中的本层主定义，`overview/` 独立存放整理中的材料 |
| `analysis/` → `srs/` → `requirements/` | 系统 SDX；PRD/ASD/TDS ∈ `REQUIREMENT-{IDEA-ID}/`，ASD 列应用承接，DSD 正文归应用；见 [交付入口](requirements/README.md) |
| `adr/` | 系统层决策 + `CONTEXT.md` |
| `application-slots/application-{NAME}/` | 应用镜像软链入口 |
| `knowledge-links.yaml` | parent 一条，为业务；child 为应用；键均为 `name` / `label`，不写层前缀 |
| `TODO-LIST.md` | 烤干未闭合代办（本目录 = `{DOC_DIR}`）；变更溯源用 git。元仓全书仍在仓根 |

路径总则：[knowledge-layout § 四层文档根](../agent/modules/knowledge/instance/contracts/storage.md#四层文档根) · [§ 文件与目录落点](../agent/modules/knowledge/instance/contracts/storage.md#文件与目录落点) · [§ overview](../agent/modules/knowledge/instance/contracts/storage.md#overview) · [§ SDX 与 KNOWLEDGE_TYPE](../agent/modules/knowledge/instance/contracts/storage.md#sdx-与-knowledge_type)。

## 五视角与证据

按[四层设计](../DESIGN.md#2-四层五视角与知识载体)划分责任。表中主题不增加实体类型。不适用须写明依据，证据不足标待核实。

| 视角 | 主定义 | 引用 | 派生 | 不适用条件 |
| --- | --- | --- | --- | --- |
| 业务 | BC、AGG、AB、EVT | BO、BR、BE | 行为与事件触发链 | 纯技术处理可免业务聚合 |
| 产品 | PD、PM、FT、UC、SR | PL、ACT、RR、BR | 按步骤与身份汇总功能覆盖 | 无模块时 FT 直属 PD |
| 应用 | SYS、SC、APP、MS、AC | DC、TC、协作系统 SC | SC 与本系统 AC 多对多支撑图 | 纯技术 MS 可免 BC |
| 数据 | DD、DS、ENT | BO、属性来源 | 由 ENT 推导 DD 与 DS 关系 | 无独立逻辑存储边界时免 DS |
| 技术 | 选型、质量与恢复主题 | TC、服务条目、业务质量要求 | 从 MW、CMP 汇总实际绑定 | 无平台依赖时免服务映射 |

用能力分配、规则条款和应用回执核对承接。已确认 SC 无本系统 AC 支撑时列为设计缺口。系统全景从 SYS 和关联实体派生，注明来源及可见范围。蒸馏缓冲区独立保存候选，不充当全景或正式事实。

## 取消订单条款

沿[总体交接](../DESIGN.md#9-跨层追溯与交接)分配责任。系统为每个 APP 划定工程、部署和演进范围，至少分配一个 MS。MS 表示逻辑服务责任，无须独立部署。业务 MS 唯一映射一个 BC，纯技术 MS 可说明理由豁免。SC 唯属 SYS，与 AC 多对多。每个 AC 属于一个 MS，仅与同 MS 的 AS 多对多核对贡献。

系统交付包按五视角引用 AGG 下的 AB 与事件成立条件、FT 下的 UC 与 SR、SC 分配的 AC、ENT 属性及读写权限、质量与恢复条款。AC 写明职责与排除范围、触发场景与前置条件、逻辑输入输出、行为及后置条件、副作用、异常、幂等、一致性和验收依据。不适用项给理由。已有 SR、AB 和质量条款只引用并说明贡献，可独立变化或验证的部分保留稳定局部标识。

以下为示例。买家取消 UC 经订单 SYS 的取消 SC 分配到订单 APP 的订单 MS。按订单号关联各项，支付系统负责退款执行，订单方无权写支付账。

| 能力与局部条款 | 输入、权限与预期结果 | [应用回执](../application/DESIGN.md#六场景走查)及验收 |
| --- | --- | --- |
| 取消 AC · C01 | 买家提交订单号，按 SR 核对本人权限和可取消状态，按 AB 原子更新订单状态与取消记录 | 取消 AS 提供前后状态与记录。越权或状态不符时拒绝且无写入 |
| 库存释放 AC · C02 | 取消提交后按预占号请求释放，仅库存方可改库存 | 释放 AS 关联库存回执，重复投递只释放一次，超时查证后补偿 |
| 取消 AC · C03 | 仅已支付时按原退款请求号调用支付退款 SC，未支付按 SR 豁免 | 退款申请 AS 核对受理凭据，超时先查再重试。缺回执待核实，受理不证明到账 |

系统按条款收集各应用承担条件、实际行为、版本环境、证据、影响及缺口。对照质量条款核验重试时限和恢复结果。缺阈值时质量达标待核实。单方请求只能证明发起，跨应用结果需逐方对账。

## 系统验收二十问

以下为五个独立的设计样例。逐列沿同一范围读到底，按[跨层追溯](../DESIGN.md#9-跨层追溯与交接)核对，不能据此认定生产环境已通过。

- 新建以获批取消方案为依据，全列为目标。上线与退款受理回执待补。
- 存量逆向只给一段客服退款请求、调用及写表日志。宿主未核实前仅留候选，不能由单次调用推断全部职责。
- 纯人工以柜台规程和同笔双签原件为依据。该步骤已承接，数字化覆盖为零。
- 纯端侧以离线录屏和回调代码为依据。可确认本地校验，范围不含云端提交。
- 技术系统以自建队列服务契约、部署配置和投递回执为依据。可确认投递，故障恢复效果仍需演练。

| 问题 | 新建 | 存量逆向 | 纯人工 | 纯端侧 | 技术系统 |
| --- | --- | --- | --- | --- | --- |
| 系统服务谁？ | 买家 | 日志仅见客服账号 | 柜台顾客 | 离线填表人 | 调用方应用 |
| 归属哪个产品与产品线？ | 交易线的订单产品 | PL 与 PD 待核实 | 无软件产品 | 采集线的表单产品 | 平台线的队列产品 |
| 职责边界在哪里？ | 取消至发起退款 | 仅见退款提交 | 纸质受理至签收 | 只校验本地草稿 | 持久投递至确认 |
| 承接哪些业务活动和能力？ | 取消步骤与售后 DC | ACT 与角色映射待补 | 柜员登记与复核 | 录入步骤的格式核对 | 支撑消息 TC，业务 DC 待查 |
| 提供哪些功能？ | 申请取消 | 退款提交 | 无软件功能 | 校验草稿 | 发布与订阅 |
| 关键交互如何完成？ | 买家确认后提交 | 后台请求有回执 | 双人签字 | 输入后行内提示 | 生产者发送，消费者确认 |
| 政策与执行规则如何对应？ | BR 未发货才可取消，SR 校验发货状态 | 仅见金额检查，政策待查 | 按纸质操作规程复核 | 必填规则对应空值提示 | 重试上限按服务契约执行 |
| 有哪些上下文与聚合？ | 订单 BC 与订单聚合 | 代码对象待核实归属 | 无软件模型 | 仅格式检查，无聚合 | 纯技术 MS 免业务 BC |
| 状态如何变化？ | 订单从有效到取消 | 仅见提交，终态未知 | 登记到签收 | 草稿从无效到有效 | 消息从待投递到已确认 |
| 产生哪些事件？ | 拟发订单取消 EVT | 未取到事件日志 | 签收 BE，无 EVT | 只更新界面，无事件 | 投递回执不推定业务 EVT |
| 系统承诺哪些能力？ | 取消 SC | SC 待核实 | 无 SC | 仅端侧，无 SC | 可靠投递 SC |
| 应用和微服务如何划分？ | 交易 APP 内订单 MS | 部署清单待补 | 无 APP 或 MS | 移动 APP 内校验 MS | 队列 APP 内投递 MS |
| 各自承担哪些应用能力？ | 订单 MS 承担取消 AC | 从 AS 提取候选 AC | 柜员负责，无 AC | 字段校验 AC | 重试与确认 AC |
| 跨系统如何协作？ | 调用支付系统退款 SC | 见支付请求，接收方待核 | 当面交接 | 离线无协作 | 按订阅投递给消费系统 |
| 数据权威来源是谁？ | 订单 DD 管订单，退款结果取支付方 | 写表不足以认定权威 | 签字原件 | 本机草稿为输入依据 | 队列负责投递状态 |
| 数据如何流转和存储？ | 订单 ENT 拟映射订单表 | 日志见退款表写入 | 纸单归档 | 仅内存校验 | 消息写日志段 PDS |
| 采用哪些技术及服务？ | 拟选消息服务 | 客户端配置待核 | 无技术绑定 | 本地校验组件 | 日志存储组件 |
| 如何保障质量与恢复？ | 拟用幂等键与失败补偿 | 重试去重待验证 | 双签与副本补录 | 断网可用，重启丢草稿 | 超时重投，消费方核对去重 |
| 怎样定位真实入口和物理实现？ | 拟由取消 API 调用主 AS，待联调 | 从请求日志追到提交 AS 和写表 | 按单号查纸单，无 API | 从输入回调查校验代码，无 API | 发布 API 经主 AS 追加日志 |
| 如何反查变化及副作用？ | 门槛变化反查取消入口、退款与库存释放 | 从退款表回查写入方，其他入口未知 | 规程变化查受理单和签收人 | 必填变化回查提示与提交限制 | 重试变化回查订阅者和重复消费 |

## 同步与门禁

正式建库前核实[企业核对项](../enterprise/DESIGN.md#同步与门禁)、业务父库和产品归属。缺任一前提仅留候选。下级库只认相邻层的唯一治理父库，跨库协作不改变归属或写权限。

验收统一按 [知识校验](../agent/modules/platform/validation/contracts/quality.md) 区分本地、跨库与事实状态；来源关联按 [知识证据](../agent/modules/knowledge/instance/contracts/okf.md#来源核对) 保存。内容版本一致不代表真实实体已兼容，尚未接入的工具能力不得宣称已实现。

1. **kb-link --check / --repair** → 校验/修复 `application-slots/application-{NAME}` 软链
2. 校核 `knowledge/` 与治理约定  
3. **本层接收**：在系统侧用 kn-distill 读取应用槽位，写系统 overview；再由系统侧 kn-archive 写本层章节并回写 overview
4. **进一步上行**：由业务侧读取系统槽位，蒸馏到业务 overview，再在业务侧归档；不直蒸企业
5. 内容更新遵循各仓 Git 工作流；溯源 `git log` / `git diff`

`DOC_DIR` 与知识层均取接收方，参数见 [kn-distill](../agent/skills/kn-distill/SKILL.md)；archive 消费同层 overview，不承担跨层搬运。

全图：[knowledge-layout § 知识流水线](../agent/modules/knowledge/instance/contracts/storage.md#知识流水线)。跨层无双份主定义；内容更新按各仓 Git 工作流处理；改目录语义先改**本元库模板**再 upgrade。

## 治理引用

以下为现有治理和工具入口。与目标分层有差异时按[概要设计](../DESIGN.md#2-四层五视角与知识载体)走查，工具兼容性另验。

| 主题 | 链 |
| --- | --- |
| 本层聚焦 / 首次定义 | [knowledge-governance § 系统层](../agent/modules/knowledge/ontology/model/contracts/governance.md#系统层) |
| 引用边界 | [knowledge-governance § 业务 knowledge 引用边界](../agent/modules/knowledge/ontology/model/contracts/governance.md#业务-knowledge-引用边界) |
| 本层 OKF 模板要点 | [okf-spec § 10.3 system](../agent/modules/knowledge/instance/contracts/okf.md#103-system) |
| 其余语义 | [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)（四层 · 5A）· [glossary](../agent/modules/knowledge/ontology/model/contracts/glossary.md) · [naming-conventions](../agent/modules/knowledge/instance/contracts/identity.md) · [okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [adr-guidelines](../agent/modules/sdx/decision/contracts/adr.md) |
