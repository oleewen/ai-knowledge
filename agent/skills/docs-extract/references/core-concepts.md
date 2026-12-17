# docs-extract 核心概念

| 术语 | 含义 |
| --- | --- |
| sources | 提供事实的原始资料目录（solutions、ideas、analysis、features、requirements 等）、文件或内联文本；不是待回写对象 |
| overview | 当前唯一写入容器；四层路径与表行见 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md) |
| 关键词附录 | YAML 词表或章节映射表；筛选依据，不是来源正文 |
| 知识正文 | overview 行链接指向的章节/小节；判断是否已覆盖的依据 |
| 第三列 | 尚待归档的 delta；旧项存在不代表知识正文已覆盖 |
| A/U/D | 本轮新增、更新、删除说明；见 [modules/knowledge/instance/contracts/overview.md](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义) |

来源归一化与提炼见 [extract-spec.md](extract-spec.md)。原始资料只进入 overview 第三列；本技能不直接建实体，不维护 distill 锚点或 `DISTILL-LOG`。

## 设计原则

| 取舍 | 原因与规则位置 |
| --- | --- |
| 用目标附录筛选 | 避免来源自带术语扩大目标范围 — [关键词附录](extract-spec.md#关键词附录格式) |
| 命中后仍比对知识正文 | 词匹配不证明事实新增 — [提炼写入](extract-spec.md#提炼写入) |
| 只改当前 delta | overview 是待归档容器；旧项与无命中行须保留 |
| 来源核对留会话预览 | 不写入第三列 — [落盘与失败](workflow.md#落盘与失败) |
| 单文件完整替换，跨文件分别核对 | 降低半写与覆盖并发风险，不假称批次原子提交 |
