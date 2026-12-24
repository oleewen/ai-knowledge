# 五视角实体元数据

> **定位**：五视角实体的字段必填性、属性与例外。公共术语见 [glossary](../../ontology/model/contracts/glossary.md)；关系见 [relations](../../ontology/model/contracts/relations.md)；命名见 [naming](identity.md)；落点见 [知识布局](storage.md)；格式见 [OKF](okf.md)；治理见 [governance](../../ontology/model/contracts/governance.md)。


## 业务视角

> **定位**：业务视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../../ontology/model/contracts/relations.md)；ID 见 [命名规范](identity.md)；落点见 [知识布局](storage.md)；公共格式见 [OKF](okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../../ontology/model/contracts/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../../ontology/model/contracts/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../../ontology/model/contracts/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### VC

必填关系：无。可选：`supported_by`、`implemented_by`。

### CAP

必填：`implements_to`。可选：`mapped_by`。

### BD

必填：`children`，仅包含 BSD-L1。可选：`supports_to`；根可省略 `parent` 或写 `null`。

### BSD-L1

必填：`parent`、`level: 1`。可选：`children`、`maps_to`、`mapped_by`；`children` 按对端 `parent` 同步。

### BL

必填：`maps_to`、`mapped_by`。无 `parent`。

### BSD-L2

必填：`parent`、`level: 2`。可选：`mapped_by`（目标为 PD）。不写跨层 `children`→BSD-L3（L3 仅以 `parent` 单侧指向上层）。`level` 字段是层级判定依据，ID 不强制带 `-L2` 后缀。关系字段写在关系段。

### BS

必填：`maps_to`。可选：`mapped_by`。无 `parent`。

### BSD-L3

必填：`parent`、`level: 3`。可选：`implemented_by`。`level` 字段是层级判定依据，ID 不强制带 `-L3` 后缀。

### BC

必填：`implements_to`、`implemented_by`。可选：`supported_by`、`mapped_by`。

### AGG

必填：`implements_to`、`implemented_by`。可选：`mapped_by`。

### AB

必填：`implements_to`。可选：`mapped_by`。能力概述写入详细说明，缺省不判失败。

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

### PL

必填：`maps_to`。可选：`implemented_by`、`mapped_by`。无 `parent`。

### PD

必填：`implements_to`、`maps_to`、`implemented_by`；`maps_to` 目标为 BSD-L2，`implemented_by` **仅同层 BSP**（不登记跨层 PM）。可选：`uses_to`。不写 `mapped_by` SYS。PM→PD 由系统侧单侧声明，见 [跨层回写禁则](../../ontology/model/contracts/relations.md#动词与双向要求)。

`uses_to` 可声明消费 SYS，采用 [共享系统消费](../../ontology/model/contracts/relations.md#共享系统消费) 的单侧主定义及反向派生规则；使用 MDG/TS 仍按同层双边。SLN 汇总产品消费，不重复维护另一份声明。

### BP

必填：`implements_to`。可选：`children`。不挂入产品组成链。

### BSP

必填：`parent`、`implements_to`。`kind` 值为 `core` / `branch` / `exception`。

### PM

必填：`implements_to`、`implemented_by`。可选：`maps_to`、`depends_to`、`depended_by`。跨系统归属限制见 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)。

`maps_to` 指向 BC，只表达产品模块到限界上下文的导航；AGG、MS 与产品模块的关联按标准关系链表达，不在 PM 正文直接登记。

### FT

必填：`implements_to`、`implemented_by`。可选：`supported_by`。

### FR

必填：`implements_to`、`implemented_by`。

### UC

必填：`implements_to`。可选：`maps_to`、`mapped_by`。

### BR

必填：`implements_to`。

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

### SLN

必填：`maps_to`、`implemented_by`；后者为 BP，不登记 SYS。无 `parent`。

### SYS

必填：`implements_to`、`implemented_by`。可选：`maps_to`。两条上游边固定纯 ID，见 [关系例外](../../ontology/model/contracts/relations.md#例外与禁止)。不写 `uses_to` MDG/TS。

PD 消费本 SYS 的反向视图由 [消费声明](../../ontology/model/contracts/relations.md#共享系统消费) 汇总；不新增必填的人工 `used_by`，不把消费方写成 `maps_to`。

### APP

必填：`implements_to`、`implemented_by`。可选：`supports_to`、`uses_to`。

### MS

必填：`implements_to`。可选：`maps_to`、`uses_to`。系统层不写 `implemented_by`；API 由应用层单侧 `implements_to` 回指本 MS。

`implements_to` 恰好一个 APP；`id` 在该 APP 内唯一，跨文件完整身份按 [命名规范](identity.md#身份范围与限定引用) 表达。

### API

必填：`implements_to`。可选：`supports_to`、`maps_to`。API 为叶子；别名、方法签名、入口类型写详细说明，缺省不判失败。

API 处理过程写入详细说明，不新增独立流程实体；应用层通过 `implements_to` 回指所属 MS。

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

### MDG

必填：无。可选：`used_by`，目标为 PD。无 `parent`。

MDG 定义阶段不要求已有 DS；可实现关系由系统层 DS 单侧声明，MDG 不回写 `implemented_by`。细则见 [关系模型 · MDG 实现边](../../ontology/model/contracts/relations.md#mdg-实现边)。

### DS

必填：`implements_to`、`implemented_by`。可选：`used_by`。`implements_to` 必须指向已登记 MDG。存储类型、配置键写详细说明，缺省不判失败。

### ENT

必填：`implements_to`。可选：`maps_to`、`used_by`。系统层不写 `implemented_by`；TBL 由应用层单侧 `implements_to` 回指本 ENT。类名、物理表名写详细说明，缺省不判失败。

### TBL

必填：`implements_to`。物理表名写详细说明，缺省不判失败。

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

### TPL

必填：无。可选：无跨层 `implemented_by`→TS（由 `TS.implements_to` 单侧）。无 `parent`。`domain` 能力域：云基础设施 / DevOps / 安全 / 开发环境 / 可观测 / 地图 / 人工智能。

### TS

必填：`implements_to`。可选：`used_by`（目标为 PD）。不写跨层 `implemented_by`→MW（由 `MW.implements_to` 单侧）。

### MW

必填：`implements_to`。可选：`implemented_by`、`used_by`、`uses_to`。绑定类型、配置键写详细说明，缺省不判失败。

### CMP

必填：`implements_to`。可选属性 `maven_coordinates` 为 `groupId:artifactId:version`，写详细说明。

### 技术运行绑定的证据字段

技术视角的 `TS`、`MW`、`CMP` 可在 `ontology` 元数据中声明 `evidence_status`（`VERIFIED` / `UNVERIFIED` / `PARTIAL`）。声明为 `VERIFIED` 时须同时具有版本、配置来源、部署位置、质量要求、监控、告警、诊断、回滚、恢复依据；缺失时按待核实处理，不把登记字段本身当成验收证据。`credential_ref` 只允许 `ref:` 开头的安全引用，正文和字段都不得保存内联凭据。外部中间件绑定使用 `MW`，内部组件使用 `CMP`；技术能力可直接选用 `TC-L1`/`TC-L2`，也可经 `TS` 选用并继续追到 `MW`、`CMP`。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../../ontology/model/contracts/relations.md#允许边)；关系所在正文段见 [OKF](okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/technical/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](storage.md)，不在 meta 固化实例路径或索引开关。


## 机器可读契约

> 机器规则以 [schema.json](../../ontology/model/schemas/schema.json) 为准；上方各视角「必填/可选」散文仅作人类可读解释。
