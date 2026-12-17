# 核心概念

| 对象 | 职责与真源 |
| --- | --- |
| 实体文件 | 每实体一个 `{ID}.md`；[modules/knowledge/instance/contracts/okf.md](../../../modules/knowledge/instance/contracts/okf.md) 定义结构 |
| 视角 README | 本层实体台账与阅读入口；不承载实体长正文 |
| 层根 INDEX 实体导航块 | 静态视角导航；不扫描或复制实体表 |
| knowledge/README.md | 知识目录入口使用 README.md |
| 首次定义层 / 目录宿主 | 见 [modules/knowledge/ontology/model/contracts/governance.md](../../../modules/knowledge/ontology/model/contracts/governance.md) 与 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md)；有宿主目录不代表可复制上层实体 |
| 业务事实输入 | 只基于 `{DOC_DIR}/knowledge/**` 的已归档章节与实体；未归档的 `knowledge/overview/**` 不是已确认事实 |

## 设计原则

1. 由 INDEX 定位 `{DOC_DIR}/knowledge/**` 中已归档的章节与实体，按当前视角加载规则。
2. 实体正文、README 台账、INDEX 导航各负其责；真源分工见 [builtin-config.md](builtin-config.md)。
3. 以确认的当前单元限定写入与恢复范围，见 [gates.md](gates.md)。
