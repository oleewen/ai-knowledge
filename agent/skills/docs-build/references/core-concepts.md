# 核心概念

| 对象 | 职责与真源 |
| --- | --- |
| 实体文件 | 每实体一个 `{ID}.md`；[semantics/schema/okf.md](../../../semantics/schema/okf.md) 定义结构 |
| 视角 README | 本层实体台账与阅读入口；不承载实体长正文 |
| 层根 INDEX 第四章 | 静态视角导航；不扫描或复制实体表 |
| knowledge/index.md | OKF 目录导航，由 docs-okf 维护 |
| 首次定义层 / 目录宿主 | 见 [semantics/governance/governance.md](../../../semantics/governance/governance.md) 与 [layouts/knowledge/tree.md](../../../layouts/knowledge/tree.md)；有宿主目录不代表可复制上层实体 |

## 设计原则

1. 由 INDEX 定位已核实来源，按当前视角加载规则。
2. 实体正文、README 台账、INDEX 导航各负其责；真源分工见 [builtin-config.md](builtin-config.md)。
3. 以确认的当前单元限定写入与恢复范围，见 [gates.md](gates.md)。
