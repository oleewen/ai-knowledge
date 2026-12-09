# 五视角实体元数据

> **定位**：五视角实体的字段必填性、属性与例外。公共术语见 [glossary](../governance/glossary.md)；关系见 [relations](../schema/relations.md)；命名见 [naming](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；格式见 [OKF](../schema/okf.md)；治理见 [governance](../governance/governance.md)。


## 业务视角

> **定位**：业务视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../schema/relations.md)；ID 见 [命名规范](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；公共格式见 [OKF](../schema/okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../governance/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../governance/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../schema/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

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

允许目标与反向关系见 [实体关系模型](../schema/relations.md#允许边)；关系所在正文段见 [OKF](../schema/okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/business/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](../../layouts/knowledge/tree.md)，不在 meta 固化实例路径或索引开关。


## 产品视角

> **定位**：产品视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../schema/relations.md)；ID 见 [命名规范](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；公共格式见 [OKF](../schema/okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../governance/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../governance/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../schema/relations.md#动词与双向要求)及其例外约束。目标类型按关系模型；无值的可选属性不影响实体有效性。

### PL

必填：`maps_to`。可选：`implemented_by`、`mapped_by`。无 `parent`。

### PD

必填：`implements_to`、`maps_to`、`implemented_by`；`maps_to` 目标为 BSD-L2，`implemented_by` **仅同层 BSP**（不登记跨层 PM）。可选：`uses_to`。不写 `mapped_by` SYS。PM→PD 由系统侧单侧声明，见 [跨层回写禁则](../schema/relations.md#动词与双向要求)。

`uses_to` 可声明消费 SYS，采用 [共享系统消费](../schema/relations.md#共享系统消费) 的单侧主定义及反向派生规则；使用 MDG/TS 仍按同层双边。SLN 汇总产品消费，不重复维护另一份声明。

### BP

必填：`implements_to`。可选：`children`。不挂入产品组成链。

### BSP

必填：`parent`、`implements_to`。`kind` 值为 `core` / `branch` / `exception`。

### PM

必填：`implements_to`、`implemented_by`。可选：`maps_to`、`depends_to`、`depended_by`。跨系统归属限制见 [关系例外](../schema/relations.md#例外与禁止)。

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

允许目标与反向关系见 [实体关系模型](../schema/relations.md#允许边)；关系所在正文段见 [OKF](../schema/okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/product/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](../../layouts/knowledge/tree.md)，不在 meta 固化实例路径或索引开关。


## 应用视角

> **定位**：应用视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../schema/relations.md)；ID 见 [命名规范](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；公共格式见 [OKF](../schema/okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../governance/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../governance/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../schema/relations.md#动词与双向要求)及其例外约束。目标类型按关系模型；无值的可选属性不影响实体有效性。

### SLN

必填：`maps_to`、`implemented_by`；后者为 BP，不登记 SYS。无 `parent`。

### SYS

必填：`implements_to`、`implemented_by`。可选：`maps_to`。两条上游边固定纯 ID，见 [关系例外](../schema/relations.md#例外与禁止)。不写 `uses_to` MDG/TS。

PD 消费本 SYS 的反向视图由 [消费声明](../schema/relations.md#共享系统消费) 汇总；不新增必填的人工 `used_by`，不把消费方写成 `maps_to`。

### APP

必填：`implements_to`、`implemented_by`。可选：`supports_to`、`uses_to`。

### MS

必填：`implements_to`。可选：`maps_to`、`uses_to`。系统层不写 `implemented_by`；API 由应用层单侧 `implements_to` 回指本 MS。

`implements_to` 恰好一个 APP；`id` 在该 APP 内唯一，跨文件完整身份按 [命名规范](../governance/naming.md#身份范围与限定引用) 表达。

### API

必填：`implements_to`。可选：`supports_to`、`maps_to`。API 为叶子；别名、方法签名、入口类型写详细说明，缺省不判失败。

API 处理过程写入详细说明，不新增独立流程实体；应用层通过 `implements_to` 回指所属 MS。

`implements_to` 恰好一个已核实 MS，并能确定其 APP；缺任一归属不落正式实体。局部 `id` 在该 MS 内唯一，文件名保持局部 ID；迁移归属按 [身份迁移](../governance/governance.md#身份迁移与删除) 处理。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../schema/relations.md#允许边)；关系所在正文段见 [OKF](../schema/okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/application/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](../../layouts/knowledge/tree.md)，不在 meta 固化实例路径或索引开关。


## 数据视角

> **定位**：数据视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../schema/relations.md)；ID 见 [命名规范](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；公共格式见 [OKF](../schema/okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../governance/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../governance/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../schema/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### MDG

必填：无。可选：`used_by`，目标为 PD。无 `parent`。

MDG 定义阶段不要求已有 DS；可实现关系由系统层 DS 单侧声明，MDG 不回写 `implemented_by`。细则见 [关系模型 · MDG 实现边](../schema/relations.md#mdg-实现边)。

### DS

必填：`implements_to`、`implemented_by`。可选：`used_by`。`implements_to` 必须指向已登记 MDG。存储类型、配置键写详细说明，缺省不判失败。

### ENT

必填：`implements_to`。可选：`maps_to`、`used_by`。系统层不写 `implemented_by`；TBL 由应用层单侧 `implements_to` 回指本 ENT。类名、物理表名写详细说明，缺省不判失败。

### TBL

必填：`implements_to`。物理表名写详细说明，缺省不判失败。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../schema/relations.md#允许边)；关系所在正文段见 [OKF](../schema/okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/data/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](../../layouts/knowledge/tree.md)，不在 meta 固化实例路径或索引开关。


## 技术视角

> **定位**：技术视角实体的字段必填性、属性与例外。首次定义层见 [治理规则](../governance/governance.md#各层聚焦摘要)；关系目标和双向规则见 [关系模型](../schema/relations.md)；ID 见 [命名规范](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；公共格式见 [OKF](../schema/okf.md)。

## 1. 实体总表

实体类型统一见 [术语表](../governance/glossary.md#实体缩写登记)，层归属统一见 [治理规则](../governance/governance.md#各层聚焦摘要)。本文件不重复总表、路径和跨视角边表。

## 2. 实体细则

下列“可选”仍受 [反向同步规则](../schema/relations.md#动词与双向要求)约束：对端已声明关系时，反向字段必须填写。目标类型按关系模型；无值的可选属性不影响实体有效性。

### TPL

必填：无。可选：无跨层 `implemented_by`→TS（由 `TS.implements_to` 单侧）。无 `parent`。`domain` 能力域：云基础设施 / DevOps / 安全 / 开发环境 / 可观测 / 地图 / 人工智能。

### TS

必填：`implements_to`。可选：`used_by`（目标为 PD）。不写跨层 `implemented_by`→MW（由 `MW.implements_to` 单侧）。

### MW

必填：`implements_to`。可选：`implemented_by`、`used_by`、`uses_to`。绑定类型、配置键写详细说明，缺省不判失败。

### CMP

必填：`implements_to`。可选属性 `maven_coordinates` 为 `groupId:artifactId:version`，写详细说明。

## 3. 跨视角出边

允许目标与反向关系见 [实体关系模型](../schema/relations.md#允许边)；关系所在正文段见 [OKF](../schema/okf.md)。字段是否必填以本文件 §2 为准。

## 4. 层入口

实体台账见各层 `knowledge/technical/README.md`；目录入口见各层 `knowledge/README.md`。生成与维护职责见 [知识布局](../../layouts/knowledge/tree.md)，不在 meta 固化实例路径或索引开关。


## 机器可读契约

> 机器规则以本 JSON 块为准；上方各视角「必填/可选」散文仅作人类可读解释，生成 `shapes.ttl` 必填性只解析本块。

<!-- ai-knowledge:schema:fields -->
```json
{
  "fields": {
    "MDG": {
      "required": [],
      "optional": [
        "used_by→PD"
      ],
      "forbidden": [
        "implemented_by"
      ]
    },
    "DS": {
      "required": [
        "implements_to→MDG",
        "implemented_by"
      ],
      "optional": [
        "used_by"
      ]
    },
    "ENT": {
      "required": [
        "implements_to→DS"
      ],
      "optional": [
        "maps_to→AGG",
        "used_by"
      ],
      "forbidden": [
        "implemented_by"
      ]
    },
    "TBL": {
      "required": [
        "implements_to→ENT"
      ]
    },
    "VC": {
      "required": [],
      "optional": [
        "supported_by",
        "implemented_by"
      ]
    },
    "CAP": {
      "required": [
        "implements_to"
      ],
      "optional": [
        "mapped_by"
      ]
    },
    "BD": {
      "required": [
        "children→BSD-L1"
      ],
      "optional": [
        "supports_to"
      ]
    },
    "BSD-L1": {
      "required": [
        "parent",
        "level"
      ],
      "optional": [
        "children",
        "maps_to",
        "mapped_by"
      ]
    },
    "BL": {
      "required": [
        "maps_to"
      ],
      "optional": [
        "mapped_by"
      ]
    },
    "BSD-L2": {
      "required": [
        "parent",
        "level"
      ],
      "optional": [
        "mapped_by→PD"
      ],
      "forbidden": [
        "children→BSD-L3"
      ]
    },
    "BS": {
      "required": [
        "maps_to"
      ],
      "optional": [
        "mapped_by"
      ]
    },
    "BSD-L3": {
      "required": [
        "parent",
        "level"
      ],
      "optional": [
        "implemented_by"
      ]
    },
    "BC": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "supported_by",
        "mapped_by"
      ]
    },
    "AGG": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "mapped_by"
      ]
    },
    "AB": {
      "required": [
        "implements_to"
      ],
      "optional": [
        "mapped_by"
      ]
    },
    "PL": {
      "required": [
        "maps_to"
      ],
      "optional": [
        "implemented_by",
        "mapped_by"
      ]
    },
    "PD": {
      "required": [
        "implements_to",
        "maps_to→BSD-L2",
        "implemented_by→BSP"
      ],
      "optional": [
        "uses_to"
      ],
      "forbidden": [
        "mapped_by→SYS",
        "implemented_by→PM"
      ]
    },
    "BP": {
      "required": [
        "implements_to"
      ],
      "optional": [
        "children"
      ]
    },
    "BSP": {
      "required": [
        "parent",
        "implements_to"
      ],
      "kind": [
        "core",
        "branch",
        "exception"
      ]
    },
    "PM": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "maps_to→BC",
        "depends_to",
        "depended_by"
      ]
    },
    "FT": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "supported_by"
      ]
    },
    "FR": {
      "required": [
        "implements_to",
        "implemented_by"
      ]
    },
    "UC": {
      "required": [
        "implements_to"
      ],
      "optional": [
        "maps_to",
        "mapped_by"
      ]
    },
    "BR": {
      "required": [
        "implements_to"
      ]
    },
    "SLN": {
      "required": [
        "maps_to",
        "implemented_by→BP"
      ],
      "forbidden": [
        "implemented_by→SYS"
      ]
    },
    "SYS": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "maps_to"
      ],
      "forbidden": [
        "uses_to→MDG",
        "uses_to→TS"
      ]
    },
    "APP": {
      "required": [
        "implements_to",
        "implemented_by"
      ],
      "optional": [
        "supports_to",
        "uses_to"
      ]
    },
    "MS": {
      "required": [
        "implements_to→APP"
      ],
      "optional": [
        "maps_to",
        "uses_to"
      ],
      "forbidden": [
        "implemented_by"
      ]
    },
    "API": {
      "required": [
        "implements_to→MS"
      ],
      "optional": [
        "supports_to",
        "maps_to"
      ]
    },
    "TPL": {
      "required": [],
      "optional": [
        "domain"
      ],
      "forbidden": [
        "implemented_by"
      ]
    },
    "TS": {
      "required": [
        "implements_to→TPL"
      ],
      "optional": [
        "used_by→PD"
      ],
      "forbidden": [
        "implemented_by"
      ]
    },
    "MW": {
      "required": [
        "implements_to→TS"
      ],
      "optional": [
        "implemented_by",
        "used_by",
        "uses_to"
      ]
    },
    "CMP": {
      "required": [
        "implements_to→MW"
      ],
      "optional": [
        "maven_coordinates"
      ]
    }
  }
}
```
