# 五视角实体元数据

> **定位**：五视角实体的字段必填性、属性与例外。公共术语见 [glossary](../../ontology/model/contracts/glossary.md)；关系见 [relations](../../ontology/model/contracts/relations.md)；命名见 [naming](identity.md)；落点见 [知识布局](storage.md)；格式见 [OKF](okf.md)；治理见 [governance](../../ontology/model/contracts/governance.md)。


## 业务视角

> **定位**：业务视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### VC

用 `responsibility_org` 记录整体结果责任组织，`children` 回指各 VS。可选 `supported_by` 指向 BD。

### VS

用唯一 `parent` 指向 VC，记录需求触发 `trigger`、接收者 `target`、结果 `outcome` 和唯一端到端责任组织 `end_to_end_owner`。历史责任字段 `responsibility_org` 或 `responsible_org` 只能择一替代。

`stages` 为 JSON 数组字符串。每个 VSS 用宿主 VS 和稳定局部 `id` 定位，重排保留标识。记录参与者 `participants`、增量价值 `incremental_value`、进入与退出条件 `entry_condition`、`exit_condition`、输入输出 `inputs`、`outputs`、交接 `handoff` 和所需能力标识数组 `required_ec`。空数组表示已核实无依赖，未读阶段或缺字段时依赖待核实。可另用 `stage_owner` 指定阶段结果责任，不由参与者推定。

### EC

必填：唯一 `maps_to`（BD 或任一级 BSD）。可选：`mapped_by`、`parent`、`children`、`uses_to`、`supports_to`。子能力的责任域必须等于父能力的责任域或位于其下。从 VSS 的 `required_ec` 反查价值流和价值链，旧 VC 直连仅供历史核对。

### BD

必填：`children`，仅包含 BSD-L1。可选：`supports_to`、`mapped_by`、`uses_to`；根可省略 `parent` 或写 `null`。

### BSD-L1

必填：`parent`、`level: 1`。父级为 BD。有直接子域时用 `children` 回指。可选：`mapped_by`、`uses_to`。

### BU

企业登记组织和经营单元，参与方案不改变主责归属。

### BSD-L2

二级及更深子域由企业维护，登记唯一 `parent` 指向紧邻上级子域，上级用 `children` 回指同层直接子域，可登记 `mapped_by`、`uses_to`。各级按父链追到 BD，业务与系统层仅引用。

### BS

企业登记方案使命、边界和唯一主责组织 `responsibility_org`。即使不建模 BU，也须单独核实主责组织。`applies_to_bu` 可列多个参与单元。

`ec_assignments` 用 JSON 数组字符串逐项登记能力 `ec`、角色 `role`（主责、协同或使用）、承接组织 `organization`、服务范围 `scope`、服务对象 `service_users` 和承接要求 `requirement`。必要时用 `vss` 限定价值流和阶段。按 EC 唯一责任域分别汇总三个角色，分配中不再写 `domain`。主责域与协同域的并集为承担域。

### BC

必填：`implements_to`、`implemented_by`。可选：`supported_by`、`mapped_by`。

### AGG

必填：`implements_to`、`implemented_by`。可选：`mapped_by`。

### AB

必填：`implements_to`。可选：`mapped_by`。唯一归属 AGG，说明行为和事件成立条件。实现可落在事务脚本、对象或服务中。

### DE

说明身份、状态与生命周期、行为、不变量、校验和实现位置。按实际关联 AGG、映射 ENT，内存对象可无持久化。

### VO

说明值组成、等值与校验规则、计算、复用范围及实现位置。可跨聚合复用，按需注明属性映射。

### DMS

按跨对象判断或运算独立建档，说明职责、输入输出和实现位置。按需关联领域职责，不独占行为或事件。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/business/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 产品视角

> **定位**：产品视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)及其例外约束。目标类型按关系模型；无值的可选属性不影响实体有效性。

### BS

目标为 Business Solution；记录主责组织、范围与边界、参与价值流和 EC 分配。旧 PL/SLN 只作迁移输入。

### PL

业务库 PL 用唯一 `parent` 指向 BS。企业产品分类章的 `product_dimensions` 逐维定义单选或多选、适用 BS 或全部、允许值。PL 按适用范围用 `product_classes` 字符串数组引用 `维度=值`，无要求可省略。方案领域取所属 BS 的承担域，能力领域按支撑的 DC 单独派生。规划 PL 使用 `planning_status: planned` 和业务库文档根相对的 `plan_ref`（Markdown 文件，可含锚点）。跨方案使用不变更归属，企业汇总止于 PL。

### PD

每个产品唯一归属一条 PL，与 SYS 一一对应。技术供给由 PL 维护，见 [跨层回写禁则](../../ontology/model/contracts/relations.md#动词与双向要求)。

`uses_to` 可声明消费 SYS，采用 [共享系统消费](../../ontology/model/contracts/relations.md#共享系统消费) 的单侧主定义及反向派生规则；BS 汇总产品消费，不重复维护另一份声明。

### BP

必填：`implements_to`。可选：`children`。不挂入产品组成链。

### ST（流程步骤）

内嵌于 BP，保存稳定局部标识、执行主体和方式、关联 ACT/RR、控制条件及去向。控制节点无需虚构 ACT 或 DC。

### PM

必填：`implements_to`、`implemented_by`。可选：`maps_to`、`depends_to`、`depended_by`。跨系统归属限制见 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)。

`maps_to` 指向 BC，只表达产品模块到限界上下文的导航；AGG、MS 与产品模块的关联按标准关系链表达，不在 PM 正文直接登记。

### FT

以 parent 唯一指向 PM 或 PD，要求条目保留稳定局部标识。

阶段 FR 仅映射 FT 或要求条目，UC 直接归属 FT。

### UC

以 parent 唯一指向 FT。可选：`maps_to`、`mapped_by`。

### BR

业务规则 BR 归属业务层，记录政策、适用范围、生效期和例外；系统规则 SR 记录可执行条件、结果和异常，与 BR 多对多。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/product/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 应用视角

> **定位**：应用视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)及其例外约束。目标类型按关系模型；无值的可选属性不影响实体有效性。

### SYS

主产品用 `maps_to` 指向唯一 PD，见 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)。不写 `uses_to` DD/TC。

PD 消费本 SYS 的反向视图由 [消费声明](../../ontology/model/contracts/relations.md#共享系统消费) 汇总；不新增必填的人工 `used_by`，不把消费方写成 `maps_to`。

### APP

必填：`implements_to`、`implemented_by`。可选：`supports_to`、`uses_to`。

### MS

必填：`implements_to`。可选：`maps_to`、`uses_to`。同层 AC 反向登记在 `implemented_by`，AS、API 由应用层单侧 `implements_to` 回指本 MS。

`implements_to` 恰好一个 APP；`id` 在该 APP 内唯一，跨文件完整身份按 [命名规范](identity.md#身份范围与限定引用) 表达。

### SC

唯一归属 SYS，按承担范围核对多个 AC 的贡献。同一 AC 可贡献给多个 SC。

### AC 与 AS

系统 AC 与应用 AS 各归属一个 MS，同 MS 内多对多。AC 用稳定局部标识区分可独立验收的责任条款。AS 用 `implements_to` 指向宿主及所承担的 AC，详细说明逐条注明适用条件、分担范围与缺口。部分贡献不能推定全覆盖。缺上层定义时记录本地用途，承接待核实。

AS 按独立操作建档，说明触发方、实现定位、编排、事务、实际读写、副作用、异常、重试和补偿。内部 AS 可以没有直接入口，记录调用来源。模块专题按稳定局部标识记录分层、职责、允许依赖、禁止路径及扩展点，外部依赖引用实际对象。

### API

AS、API 完整身份均含 APP 和 MS。API 必须以 `implements_to` 指向唯一宿主 MS，默认同时指向同 MS 的唯一主要 AS。条件分发可指向同 MS 多个 AS，须逐项给出条件、目标、路由依据与未匹配处理。无据多目标或跨宿主目标不通过。更换主要 AS 保留 API 身份，复核双向引用与消费者兼容性。

简单入口允许无 AS，须保留 MS 宿主并给出实现定位、直接响应依据及无独立操作的理由。缺证列为待核实，不虚构操作。

可选 `supports_to`、`maps_to`。详细说明按入口类型记录交互、认证授权、失败、兼容、实现定位和操作映射。别名和方法签名按需保留，执行过程见 AS。

`implements_to` 恰好一个已核实 MS，并能确定其 APP；缺任一归属不落正式实体。局部 `id` 在该 MS 内唯一，文件名保持局部 ID；迁移归属按 [身份迁移](../../ontology/model/contracts/governance.md#身份迁移与删除) 处理。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/application/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 数据视角

> **定位**：数据视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### DD

必填：无。可选：`used_by`，目标为 PD。无 `parent`。

DD 由唯一系统库主定义。通过 ENT 核实共享存储中的属性权威来源。细则见 [关系模型 · DD 实现边](../../ontology/model/contracts/relations.md#dd-实现边)。

### DS

必填：`implements_to`、`implemented_by`。可选：`used_by`。按 ENT 区分同一存储内的数据域。存储类型、配置键写详细说明，缺省不判失败。

### ENT

必填：`implements_to`。可选：`maps_to`、`used_by`。系统层不写 `implemented_by`；TBL 由应用层单侧 `implements_to` 回指本 ENT。类名、物理表名写详细说明，缺省不判失败。

### TBL

记录物理表用途、关键约束、实际读写及 DDL 依据。按实际映射用 `implements_to` 指向相关 ENT。纯技术表注明用途，可无 ENT。

### PDS

记录非表结构的组织方式、访问路径、读写方、生命周期和清理策略。按实际映射关联 ENT。快照按载体选 TBL 或 PDS。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/data/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 技术视角

> **定位**：技术视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### PL（技术服务型产品线）

技术服务型 PL 归属 BS，内嵌可引用的服务目录、服务等级、接入限制、兼容与退出要求；PL 与 TC 多对多，企业在 TC 维护准入、推荐、淘汰和例外。

### MW

用 `implements_to` 单侧指向所属 APP，可直接绑定 TC 或引用 PL 服务条目。说明用途、配置来源和失效影响。

### CMP

用 `implements_to` 单侧指向所属 APP，可绑定 TC 和零到多个 MW。说明内部职责、复用范围、依赖和实现位置。普通依赖无需建档。可选属性 `maven_coordinates` 为 `groupId:artifactId:version`，写详细说明。

### 技术运行绑定的证据字段

技术视角的 `MW`、`CMP` 可在 `ontology` 元数据中声明 `evidence_status`（`VERIFIED` / `UNVERIFIED` / `PARTIAL`）。声明为 `VERIFIED` 时须同时具有版本、配置来源、部署位置、质量要求、监控、告警、诊断、回滚、恢复依据；缺失时按待核实处理，不把登记字段本身当成验收证据。`credential_ref` 只允许 `ref:` 开头的安全引用，正文和字段都不得保存内联凭据。外部中间件绑定使用 `MW`，内部组件使用 `CMP`；技术能力 `TC` 只在企业层定义，可直接引用并可多级分解；平台由技术服务型 PL 登记并内嵌服务目录。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/technical/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 机器可读契约

> 机器规则以 [schema.json](../../ontology/model/schemas/schema.json) 为准；上方各视角「必填/可选」散文仅作人类可读解释。
