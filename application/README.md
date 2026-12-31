---
type: Documentation Root
tags: [governance]
title: "应用知识库（顶层 `application/`）"
---
# 应用知识库（顶层 `application/`）

每个 APP 在源码仓维护一个逻辑应用库。`knowledge/` 按五视角组织 DE、VO、DMS、AS、API、TBL、PDS、MW、CMP。APP/MS 由系统层首次定义。无父库时先[预登记本地身份](README-s.md#无父库建档)，接入时核对[同名冲突与回退](README-c.md#接入走查)。

- 单仓多应用分别列出包含、排除与共享路径。例如订单库只跟踪 `orders/`，支付库只跟踪 `payments/`，两者另列 `shared/`。支付专属变更不推进订单基线，共享变更由两库分别核实。
- 多仓应用由主仓承载唯一知识正文。例如订单主仓关联履约仓的 `dispatch/`，逐仓记录仓库、源码范围、主干、已核实提交、符号、时间和未覆盖路径。关联仓不可读时标待核实，不能沿用主仓提交。

| 读什么 | 文件 |
|--------|------|
| 知识地图 | [INDEX-GUIDE.md](INDEX-GUIDE.md) |
| 仓库入口 | [README.md](README.md) |
| 本层设计入口 | [DESIGN.md](DESIGN.md) |
| 五视角入口 | [knowledge/README.md](knowledge/README.md) |

初始化：`kb-init --layer application`；库关系由 `/kb-link` 预览并按授权维护。历史接入说明见 [README-s.md](README-s.md)、[README-c.md](README-c.md)。

按需：[adr/](adr/README.md) · [analysis/](analysis/README.md) · [srs/](srs/README.md) · [requirements/](requirements/README.md)；贡献门禁见 [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)

模板占位：`*-EXAMPLE`（最小演示链，可替换）。

规范：[okf-spec](../agent/modules/knowledge/instance/contracts/okf.md) · [knowledge-layout](../agent/modules/knowledge/instance/contracts/storage.md)；语义 SSOT 经 [DESIGN.md](DESIGN.md) → [knowledge-governance](../agent/modules/knowledge/ontology/model/contracts/governance.md)

五视角的字段与例外见[视角契约](../agent/modules/knowledge/instance/contracts/perspective-meta.md)。

## 五视角样例验收

按[实体索引](INDEX-GUIDE.md#32-实体导航)核对完整身份、台账和三段正文。以下是设计样例的判定依据，生产源码和外库覆盖待核实。

| 入口 | 正例 | 不成立的推论 |
| --- | --- | --- |
| [业务](knowledge/business/README.md) | 创建脚本操作 DE，退款两个 DMS 复用 VO | 无 DMS 就缺行为，或一次额度判断就能证明退款成功 |
| [产品](knowledge/product/README.md) | 从 FT、UC 追到角色、适用入口和结果，另查 SR | 共用 AS 就能共用权限 |
| [应用](knowledge/application/chapters/application-interface-management.md) | 从 API 追到同宿主 AS，再核对 AC 条款 | 无路由依据的多个目标可通过，或内部操作必须有入口 |
| [数据](knowledge/data/chapters/data-model.md) | 核实 TBL、PDS 的载体、投影与实际读写 | 同目录即同一 ENT，或逻辑权限即可证明实际写入 |
| [技术](knowledge/technical/chapters/technical-middleware.md) | 从两个 MW 反查同一 CMP 和受影响操作 | 单一目录能证明全部绑定或运行状态 |

身份变更另查[迁移清单](README-c.md#旧身份迁移清单)。新建路径以布局契约为准，不复制旧样例路径。按[维护记录](../agent/modules/knowledge/instance/contracts/okf.md#应用维护记录)区分已核实范围和未决格式。
