# 实体关系模型

> **定位**：六组关系动词、允许边、反向同步、例外与废弃关系的唯一真源。实体类型见 [术语表](glossary.md#实体缩写登记)；首次定义与基数见 [治理规则](governance.md)；字段必填性见五视角 meta；链接形态见 [引用规范](../../../federation/contracts/federation.md)。

## 动词与双向要求

是否必填由五视角 meta 决定。**同层**关系一侧存在时，对端须填写反向关系。树根省略 `parent`。混列目标按[完整身份](../../../instance/contracts/identity.md#身份范围与限定引用)的末段 ID 前缀辨型。

**跨层回写禁则**（四层通吃）：目标实体的首次定义层低于宿主所在层时，宿主不得在关系段登记该目标（含 `children` / `implemented_by` / `mapped_by` / `supported_by` / `used_by` / `depended_by`）。父子 / 实现 / 对标 / 支撑边由更低层（或同层）的 `parent` / `implements_to` / `maps_to` / `supports_to` 单侧指向上层；上层不人工回写。正文亦不得点名下层首次定义实体 ID，见 [引用规范](../../../federation/contracts/federation.md)。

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

技术能力追迹补充：业务层不再定义独立 TS；`TC` 仅在企业层定义，可多级分解但深度与库层无关，并可经 `parent`/`implements_to` 关联 `TC`。技术平台纳入技术服务型 `PD`，其服务目录内嵌于 PD；系统/应用引用 `TC` 或技术服务型 `PD`。`MW` 经 `implements_to` 指向 `TC`，`CMP` 经 `implements_to` 指向 `MW`；MW 表示外部中间件绑定，CMP 表示内部组件。

| 出边 | 宿主 → 目标 |
| --- | --- |
| `parent` | DC→DC/EC；VS→VC；BSD-L1→BD；BSD-L2→BSD-L1；BO→BO；TC→TC；ACT→BP；BS→BD/BSD-L1；SCN→BP/BS；BI→BS；BP→BS |
| `children` | `parent` 的对端（**仅同层**；跨层 L2↛L3、公司↛方案等不回写） |
| `implements_to` | EC→VC；SC→DC；AC→SC；AB→AGG；AGG→BC；BC→BSD-L2；FT→SC；API→AC/SC/MS；SYS→BU；APP→SYS；MS→APP；DS→DD；ENT→DS；TBL→ENT；CMP→MW；PDS→ENT；DC→EC；AB→DMS；DMS→AGG；VO→BC；BR→FR；AB→AC；API→MS；SCN→DC；BO→AGG |
| `implemented_by` | `implements_to` 的对端（**仅同层**；跨层由实现方单侧，上层不回写） |
| `maps_to` | PD→BU/BS/BO/DC；BS→EC；BU→BD；BO→BO/DD/AGG；DC→BD/BSD；BC→BSD-L2；SCN→BO/BP；BO→DD；SYS→PD；PM→BC；API→UC；UC→AB；APP→BC；SC→DC；BR→FR；TC→TC |
| `mapped_by` | `maps_to` 的对端（**仅同层**；`SYS→PD` 不回写 `PD.mapped_by`） |
| `supports_to` | BD→VC；EC→VC；DC→EC；AC→SC；SCN→DC；BS→EC；APP→BC；API→FT；AB→AC/SC；TC→TC |
| `supported_by` | `supports_to` 的对端（跨层不回写） |
| `uses_to` | DC→SC/SC；SC→SC；AC→SC/AC；SYS→TC；APP→TC/MW/DS；API→ENT/AC；PD→SYS；SCN→BP/DC/RR/BO；BP→ACT/RR/DC/BO；MS→ENT；BO→DD；UC/FR→SC；RR→AC/API；UC→AC/SC；FT→SC；BS→EC/DC/RR；ACT→RR/DC/BO；SR→SC；BI→VS/BS |
| `used_by` | `uses_to` 的对端（同层双边；`PD→SYS` 见消费专节） |
| `depends_to` / `depended_by` | PM↔PM |

## DD 实现边

`DS.implements_to DD` 由系统层 DS 单侧声明；DD 定义阶段只表达主数据域边界与产品消费关系，不要求已有 DS，也不回写 `implemented_by`。系统侧 DS 的 `implements_to` 必填且必须指向已登记 DD；反向 `DD.implemented_by` 视为派生视图，不人工维护。

该单侧例外归入跨层回写禁则；不改变 `PD.uses_to DD`、ENT 归属和其他同层双边规则。

## 共享系统消费

`PD.uses_to SYS` 表示产品消费系统能力，可跨库、多对多。该边由消费方 PD **单侧主定义**（跨层使用边，非实现回写）；SYS 的 `used_by` 消费视图由声明汇总，不作为人工回写的第二事实源；SLN 按其产品汇总。仅该消费边允许上层关系段出现下层 SYS 纯 ID。`PD→BO/BS/DC` 为同层或业务规则关系，按允许边维护。

消费不改变 SYS 的治理 parent、`implements_to SLN` 或 `maps_to PD`。原 SYS→PD 对标边仍按 [治理基数](governance.md#四层职责边界) 双方至多一个；消费边不计入该基数。声明消费不代表提供方承诺服务或授予访问权限。

PD 的 `uses_to` 写纯 SYS ID；跨库目标位置按 [联邦配置](../../../federation/contracts/federation.md) 登记，不手写下层 HTTP、不新增 child 槽位。反向视图必须标明覆盖范围，外库不可读时标待核实，不能将局部汇总当全量消费关系；校验见 [统一校验](../../../../platform/validation/contracts/quality.md)。

## 例外与禁止

- 跨层回写禁则优先于一般双向要求；典型单侧：`PM→PD`、`SYS→BU`、`SYS→PD`、`DS→DD`、`MW→TC`、`BSD-L2→BSD-L1`（仅 `parent`）等。
- 解决方案不回写 `SLN.implemented_by` SYS、`PD.mapped_by` SYS、`PD.implemented_by` PM。
- SYS 不 `uses_to` DD/TC，由 PD 声明使用；禁止 SYS 绕过 PD 对标 PL。
- 禁止跨系统 PM→PD；`SYS.maps_to` PD 与该 `PD.maps_to` BSD-L2 成对填写。
- 实例使用方不直接写入下层主定义实体；禁止 FT↔UC 直连；MW 不替代 MS/API。旧 TPL、ROLE、BSP 关系只作迁移输入，不作为目标关系。
- 除 `PD.uses_to SYS` 外，上层正文与回写类关系段不得点名下层首次定义实体；其他引用形态见 [引用规范](../../../federation/contracts/federation.md)。

## 领域扩展关系

本页与 `schema.json` 的 `properties.relations` 只收**通用关系**（上表六对）。**领域关系**（结算、计费等特定业务的动词）不进元本体：元本体不登记业务专属类（如 `ChargeBill` / `Settlement`），也不在 `classes.types` 或 `properties.relations` 中保留这类条目。

领域 schema 是领域关系与领域类的声明位置：

- 领域类在 `classes` 中登记，`hierarchy` 指向已登记的元本体类型，`subClassOf` 写 `meta:<类型>`（或元本体命名空间前缀），随命名空间一起合并。
- 领域关系在 `properties.relations` 中声明 `verb` / `reverse` / `label` / `description`，并同时给 `domain` 与 `range`（或按元本体约定给 `deferral`）。领域关系不得与元本体已声明的 verb/reverse 重名。
- `relations.allowed_edges` 属元本体资产，领域 schema 不能再写同名 key（`compose_schemas` 对同名 key 判重）。领域关系的允许边由实体图的 `_relation_rules` 从声明的 `domain`/`range` 派生（反向按 `reverse` 生成），领域实体按领域类 id（`type`）匹配；统一校验（`knowledge_validation`）同样读取 `{DOC_DIR}/ontology/schema.json` 的领域类与关系：领域类实体的 `type` 取领域类 id、`hierarchy` 须等于该类声明的元层级，领域关系的允许边按其 `domain`/`range` 派生并同样生成反向边。
- 元本体 `properties.relations` 不保留“已声明但没有对应 `allowed_edges` 条目”的关系；出现这类条目即按领域关系移出元本体。

允许边匹配与派生只有一份实现：`edge_rules.py`（kind 规范化、实体候选 kind、允许边匹配、反向动词表、声明式端点并入）。实体图与统一校验各自装配数据后调用它，不再各写一份；反向动词表双向登记，因此只声明反向动词（`children` / `*_by` / 领域关系的 `reverse`）而对端缺正向动词时，两条路径同样判 `relations.reverse` 失败。三条校验路径（统一校验、`validate.py`、engine CLI）的判定一致性由集成用例 `test_ontology_paths_parity.py` 覆盖。

## 已废（勿再用）

`implements_*_ids`、`implements_to_vc`、`implemented_by_cap`、`implemented_by_app_id`、`implemented_by_service_ids`、`supports_to_vc`、`supported_by_bd`、带后缀的 `maps_to_*`、`uses_*_ids`、`apis`、`aggregates`、`abilities`、`persisted_as_*`、`owned_by_app_id`、`bound_app_id`、`parent_tsd_id` / `parent_tpl_id` / `parent_mw_id` / `parent_app_id`、`relies_on_context_ids`、`invokes_api_ids`、`depends_pm_ids`、`map_to_api_id`、`maps_to_cap_ids`、`authoritative_mdg_id`、`root_entity` / `entities`、`strategic_classification`。

组成关系使用 `implements_to`；上表字段名禁止平行并存。路径父级提取见 [知识布局](../../../instance/contracts/storage.md)。

## 机器可读契约

> 机器规则以 [schema.json](../schemas/schema.json) 为准；上方「允许边」「例外与禁止」等散文仅作人类可读解释。
