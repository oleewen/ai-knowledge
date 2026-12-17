# sdx-domains 核心概念

## 产物与身份

`DOMAIN-MAP.md` 是 VC/BD/分域文档的导航总图。`DOMAIN-{BD-ID}.md` 解释一个已有业务域如何支撑价值链，不是新 knowledge 实体或交付包。

新建示例：已有 `BD-ORDER`，文件名与 `id` 为 `DOMAIN-BD-ORDER`。历史文档若已采用 `DOMAIN-EXAMPLE` 等命名，先核对其对应 BD 与总图引用，保留名称；不要自动迁移。

字段和章骨架以 [总图模板](../assets/domain-map-template.md)、[分域模板](../assets/domain-template.md) 为准。

## 关系核对

治理真源：[modules/knowledge/ontology/model/contracts/governance.md](../../../modules/knowledge/ontology/model/contracts/governance.md)「公司层」与「核心映射」。本技能读取以下关系，不重新定义或写回它们：

| 要回答的问题 | 读取的已有关系 |
| --- | --- |
| 哪条 BD 支撑 VC | BD `supports_to` VC |
| 哪些一级子域承担能力 | BD `children` BSD-L1；BSD-L1 `parent` BD |
| 子域怎样支撑价值链 | BSD-L1 `maps_to` CAP；CAP `implements_to` VC |
| 对接哪条产品线 | 已有 BL/PL 映射或确认材料；PL 用纯 ID |

BSD 的层级以实体 `level` 与关系核实，不从名称猜测。PL 的定义属于解决方案层；公司域文档不复制其正文。未核实关系标缺口，不从目录邻接或名字相似推导。

## 证据与缺口

从目标库索引下钻到本段实际涉及的实体。文件、用户材料与既有域文档矛盾时，展示冲突并确认，不能自行将新说法写成 knowledge 事实。

公司语义与边界以 [知识治理](../../../modules/knowledge/ontology/model/contracts/governance.md) 为准；目录以 [知识布局](../../../modules/knowledge/instance/contracts/storage.md) 为准；产物结构以本技能模板为准。发现冲突时报告，不把不同层的模板拼接成一份文档。

| 缺口 | 处理 |
| --- | --- |
| 当前段缺实体或关系证据 | 列出缺失依据，停止该段；不从原始需求生成新实体 |
| 后续段缺范围或 PL | 留待该段澄清；不阻塞无依赖的当前段 |
| `domains/` 不存在 | 在目标路径与创建范围已确认后创建 |
| 模板缺失 | 报告所需模板；不回退到 SOLUTION 七章 |

写作精简只改善表达，不改变实体、归属、范围或承诺。验收见 [quality-checklist.md](quality-checklist.md)。
