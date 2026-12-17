# 核心概念

| 术语 | 定义 |
| --- | --- |
| `DOC_DIR` | 实际文档相对目录；与 `KNOWLEDGE_TYPE` 分开解析 |
| `KNOWLEDGE_TYPE` | 目标层 system / solution / company；application 不属于蒸馏目标 |
| `{NAME}` | system 边为应用名，solution 边为系统名，company 边为解决方案名 |
| 源槽位 | 由知识层决定前缀、位于 `DOC_DIR` 下的联邦槽位 — [workflow.md](workflow.md) |
| `{NAME}-overview.md` | 目标层 `knowledge/overview/` 下的单元文件 |
| 全量 | 每次扫描槽位内全部已核实内容，再与目标知识正文比对；旧第三列用于保留/更新待归档工作 |
| delta | 目标知识正文尚未覆盖或已变更的要点 — [modules/knowledge/instance/contracts/overview.md](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义) |

`DISTILL-LOG` 与 `--since` 已废止。职责和粒度必须来自 [scope-clarity.md](scope-clarity.md) 落盘契约，不能从正文猜。

## 设计原则

1. 只把可晋升知识写入目标 overview 第三列。
2. 只处理联邦槽位；槽位空或非槽位源立即停或转下游。
3. 仅全量；不读写 `DISTILL-LOG`；高风险写入优先 `--dry-run`。
4. 写前按落盘契约闭合职责、粒度与跨层收束。
5. 全量比对后只写 delta，按目标层表行使用 `A/U/D`。
6. 目标层保留能力与架构表述；下层类名、接口、DDL 等不得原样上行。
7. 职责冲突不自动偏向任一侧；先给数字选项，决策落盘后再继续。
8. 一个单元只对应一个 overview；未收敛不得推进下一源。
