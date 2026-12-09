# 实体关系模型

> **定位**：六组关系动词、允许边、反向同步、例外与废弃关系的唯一真源。实体类型见 [术语表](../governance/glossary.md#实体缩写登记)；首次定义与基数见 [治理规则](../governance/governance.md)；字段必填性见五视角 meta；链接形态见 [引用规范](../linking/federation.md)。

## 动词与双向要求

是否必填由五视角 meta 决定。**同层**关系一侧存在时，对端须填写反向关系。树根省略 `parent`。混列目标按[完整身份](../governance/naming.md#身份范围与限定引用)的末段 ID 前缀辨型。

**跨层回写禁则**（四层通吃）：目标实体的首次定义层低于宿主所在层时，宿主不得在关系段登记该目标（含 `children` / `implemented_by` / `mapped_by` / `supported_by` / `used_by` / `depended_by`）。父子 / 实现 / 对标 / 支撑边由更低层（或同层）的 `parent` / `implements_to` / `maps_to` / `supports_to` 单侧指向上层；上层不人工回写。正文亦不得点名下层首次定义实体 ID，见 [引用规范](../linking/federation.md)。

| 动词对 | 含义与方向 |
| --- | --- |
| `parent` / `children` | 同类树：子指父、父列子（跨层时仅子→父，父不列子） |
| `implements_to` / `implemented_by` | 异类组成：实现者指向被实现对象；跨层时仅下层→上层 |
| `maps_to` / `mapped_by` | 对标：映射方指目标；跨层时仅映射方→目标侧按层规则 |
| `supports_to` / `supported_by` | 支撑方指被支撑对象；跨层时仅支撑方→被支撑 |
| `uses_to` / `used_by` | 使用方指被使用对象；见下文消费例外 |
| `depends_to` / `depended_by` | PM 之间依赖（同层） |

## 允许边

本表只定允许目标；是否必填由实体所属视角 meta 定义。反向边按上节生成，不维护第二份完整边表。跨层回写边不在上层宿主落盘，故不进入上层 `ALLOWED` 回写集合（见校验实现）。

| 出边 | 宿主 → 目标 |
| --- | --- |
| `parent` | BSD-L1→BD；BSD-L2→BSD-L1；BSD-L3→BSD-L2；BSP→BP |
| `children` | `parent` 的对端（**仅同层**；跨层 L2↛L3、公司↛方案等不回写） |
| `implements_to` | CAP→VC；BC→BSD-L3；AGG→BC；AB→AGG；PD→PL；PM→PD；FT→PM；FR→FT；UC/BR→FR；BP→SLN；BSP→PD；SYS→SLN；APP→SYS；MS→APP；API→MS；DS→MDG；ENT→DS；TBL→ENT；TS→TPL；MW→TS；CMP→MW |
| `implemented_by` | `implements_to` 的对端（**仅同层**；跨层由实现方单侧，上层不回写） |
| `maps_to` | BL→BSD-L1；BSD-L1→CAP；PL→BL；SLN→PL；PD→BSD-L2；BS→BSD-L2；SYS→PD；PM→BC；API→UC；UC→AB；MS→AGG；ENT→AGG |
| `mapped_by` | `maps_to` 的对端（**仅同层**；`SYS→PD` 不回写 `PD.mapped_by`） |
| `supports_to` | BD→VC；APP→BC；API→FT |
| `supported_by` | `supports_to` 的对端（跨层不回写） |
| `uses_to` | PD→MDG/TS/SYS；APP→DS/MW；MS→ENT；MW→DS |
| `used_by` | `uses_to` 的对端（同层双边；`PD→SYS` 见消费专节） |
| `depends_to` / `depended_by` | PM↔PM |

## MDG 实现边

`DS.implements_to MDG` 由系统层 DS 单侧声明；MDG 定义阶段只表达主数据域边界与产品消费关系，不要求已有 DS，也不回写 `implemented_by`。系统侧 DS 的 `implements_to` 必填且必须指向已登记 MDG；反向 `MDG.implemented_by` 视为派生视图，不人工维护。

该单侧例外归入跨层回写禁则；不改变 `PD.uses_to MDG`、ENT 归属和其他同层双边规则。

## 共享系统消费

`PD.uses_to SYS` 表示产品消费系统能力，可跨解决方案、多对多。该边由消费方 PD **单侧主定义**（跨层使用边，非实现回写）；SYS 的 `used_by` 消费视图由声明汇总，不作为人工回写的第二事实源；SLN 按其产品汇总。仅该消费边允许上层关系段出现下层 SYS 纯 ID。`PD→MDG/TS` 为同层，保持双边。

消费不改变 SYS 的治理 parent、`implements_to SLN` 或 `maps_to PD`。原 SYS→PD 对标边仍按 [治理基数](../governance/governance.md#四层职责边界) 双方至多一个；消费边不计入该基数。声明消费不代表提供方承诺服务或授予访问权限。

PD 的 `uses_to` 写纯 SYS ID；跨库目标位置按 [联邦配置](../linking/federation.md) 登记，不手写下层 HTTP、不新增 child 槽位。反向视图必须标明覆盖范围，外库不可读时标待核实，不能将局部汇总当全量消费关系；校验见 [统一校验](../quality/validation.md)。

## 例外与禁止

- 跨层回写禁则优先于一般双向要求；典型单侧：`PM→PD`、`SYS→SLN`、`SYS→PD`、`DS→MDG`、`MW→TS`、`BSD-L3→BSD-L2`（仅 `parent`）、`TS→TPL` 等。
- 解决方案不回写 `SLN.implemented_by` SYS、`PD.mapped_by` SYS、`PD.implemented_by` PM。
- SYS 不 `uses_to` MDG/TS，由 PD 声明使用；禁止 SYS 绕过 PD 对标 PL。
- 禁止跨系统 PM→PD；`SYS.maps_to` PD 与该 `PD.maps_to` BSD-L2 成对填写。
- 禁止 APP/SYS↔TPL、APP↔CMP、FT↔UC 直连；MW 不替代 MS/API。
- 除 `PD.uses_to SYS` 外，上层正文与回写类关系段不得点名下层首次定义实体；其他引用形态见 [引用规范](../linking/federation.md)。

## 已废（勿再用）

`implements_*_ids`、`implements_to_vc`、`implemented_by_cap`、`implemented_by_app_id`、`implemented_by_service_ids`、`supports_to_vc`、`supported_by_bd`、带后缀的 `maps_to_*`、`uses_*_ids`、`apis`、`aggregates`、`abilities`、`persisted_as_*`、`owned_by_app_id`、`bound_app_id`、`parent_tsd_id` / `parent_tpl_id` / `parent_mw_id` / `parent_app_id`、`relies_on_context_ids`、`invokes_api_ids`、`depends_pm_ids`、`map_to_api_id`、`maps_to_cap_ids`、`authoritative_mdg_id`、`root_entity` / `entities`、`strategic_classification`。

旧 `parent_*_id` 组成关系改用 `implements_to`；其他旧名按本文件允许边迁移，不保留平行字段。路径父级提取见 [知识布局](../../layouts/knowledge/tree.md)。

## 机器可读契约

> 机器规则以本 JSON 块为准；上方「允许边」「例外与禁止」等散文仅作人类可读解释，生成 `shapes.ttl` 只解析本块。

<!-- ai-knowledge:schema:relations -->
```json
{
  "verbs": [
    {
      "verb": "parent",
      "reverse": "children",
      "note": "同类树子指父；跨层仅子→父"
    },
    {
      "verb": "implements_to",
      "reverse": "implemented_by",
      "note": "实现者→被实现对象；跨层仅下层→上层"
    },
    {
      "verb": "maps_to",
      "reverse": "mapped_by",
      "note": "映射方→目标；跨层仅映射方→目标侧"
    },
    {
      "verb": "supports_to",
      "reverse": "supported_by",
      "note": "支撑方→被支撑；跨层仅支撑方→被支撑"
    },
    {
      "verb": "uses_to",
      "reverse": "used_by",
      "note": "使用方→被使用；PD→SYS 消费例外"
    },
    {
      "verb": "depends_to",
      "reverse": "depended_by",
      "note": "PM↔PM 同层"
    }
  ],
  "allowed_edges": {
    "parent": [
      "BSD-L1→BD",
      "BSD-L2→BSD-L1",
      "BSD-L3→BSD-L2",
      "BSP→BP"
    ],
    "children": [
      "同层 parent 对端"
    ],
    "implements_to": [
      "CAP→VC",
      "BC→BSD-L3",
      "AGG→BC",
      "AB→AGG",
      "PD→PL",
      "PM→PD",
      "FT→PM",
      "FR→FT",
      "UC→FR",
      "BR→FR",
      "BP→SLN",
      "BSP→PD",
      "SYS→SLN",
      "APP→SYS",
      "MS→APP",
      "API→MS",
      "DS→MDG",
      "ENT→DS",
      "TBL→ENT",
      "TS→TPL",
      "MW→TS",
      "CMP→MW"
    ],
    "implemented_by": [
      "同层 implements_to 对端"
    ],
    "maps_to": [
      "BL→BSD-L1",
      "BSD-L1→CAP",
      "PL→BL",
      "SLN→PL",
      "PD→BSD-L2",
      "BS→BSD-L2",
      "SYS→PD",
      "PM→BC",
      "API→UC",
      "UC→AB",
      "MS→AGG",
      "ENT→AGG"
    ],
    "mapped_by": [
      "同层 maps_to 对端"
    ],
    "supports_to": [
      "BD→VC",
      "APP→BC",
      "API→FT"
    ],
    "supported_by": [
      "同层 supports_to 对端"
    ],
    "uses_to": [
      "PD→MDG",
      "PD→TS",
      "PD→SYS",
      "APP→DS",
      "APP→MW",
      "MS→ENT",
      "MW→DS"
    ],
    "used_by": [
      "同层 uses_to 对端"
    ],
    "depends_to": [
      "PM→PM"
    ]
  },
  "forbidden": [
    {
      "id": "no_cross_layer_writeback",
      "detail": "目标首次定义层低于宿主层时宿主不得登记该目标（含 children/implemented_by/mapped_by/supported_by/used_by/depended_by）"
    },
    {
      "id": "solution_no_writeback",
      "detail": "SLN 不回写 implemented_by SYS / PD.mapped_by SYS / PD.implemented_by PM"
    },
    {
      "id": "sys_no_uses_mdg_ts",
      "detail": "SYS 不 uses_to MDG/TS，由 PD 声明；禁止 SYS 绕过 PD 对标 PL"
    },
    {
      "id": "no_cross_system_pm_pd",
      "detail": "禁止跨系统 PM→PD；SYS.maps_to PD 与 PD.maps_to BSD-L2 成对"
    },
    {
      "id": "no_direct_link",
      "detail": "禁止 APP/SYS↔TPL、APP↔CMP、FT↔UC 直连；MW 不替代 MS/API"
    },
    {
      "id": "upper_no_lower_entity",
      "detail": "除 PD.uses_to SYS 外上层正文与回写关系段不点名下层首次定义实体"
    },
    {
      "id": "mdg_single_side",
      "detail": "DS.implements_to MDG 单侧；MDG 不回写 implemented_by"
    }
  ],
  "forbidden_edges": [
    {
      "source": "SLN",
      "verb": "implemented_by",
      "target": "SYS"
    },
    {
      "source": "PD",
      "verb": "implemented_by",
      "target": "PM"
    },
    {
      "source": "MDG",
      "verb": "implemented_by",
      "target": "DS"
    },
    {
      "source": "TS",
      "verb": "implemented_by",
      "target": "MW"
    },
    {
      "source": "TPL",
      "verb": "implemented_by",
      "target": "TS"
    },
    {
      "source": "MS",
      "verb": "implemented_by",
      "target": "API"
    },
    {
      "source": "ENT",
      "verb": "implemented_by",
      "target": "TBL"
    },
    {
      "source": "PD",
      "verb": "mapped_by",
      "target": "SYS"
    },
    {
      "source": "BSD-L1",
      "verb": "children",
      "target": "BSD-L2"
    },
    {
      "source": "BSD-L2",
      "verb": "children",
      "target": "BSD-L3"
    }
  ],
  "cross_layer_backwrite": [
    {
      "source": "MS",
      "verb": "implemented_by",
      "target": "API"
    },
    {
      "source": "ENT",
      "verb": "implemented_by",
      "target": "TBL"
    }
  ],
  "cross_layer_oneside": [
    {
      "source": "PM",
      "verb": "implements_to",
      "target": "PD"
    },
    {
      "source": "SYS",
      "verb": "implements_to",
      "target": "SLN"
    },
    {
      "source": "SYS",
      "verb": "maps_to",
      "target": "PD"
    },
    {
      "source": "DS",
      "verb": "implements_to",
      "target": "MDG"
    },
    {
      "source": "MW",
      "verb": "implements_to",
      "target": "TS"
    },
    {
      "source": "TS",
      "verb": "implements_to",
      "target": "TPL"
    },
    {
      "source": "BSD-L3",
      "verb": "parent",
      "target": "BSD-L2"
    },
    {
      "source": "BSD-L2",
      "verb": "parent",
      "target": "BSD-L1"
    },
    {
      "source": "APP",
      "verb": "supports_to",
      "target": "BC"
    },
    {
      "source": "API",
      "verb": "supports_to",
      "target": "FT"
    }
  ]
}
```
