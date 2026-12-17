# docs-archive 工作流

主线：探索 → 确认书 → 写目标 → 回写 overview → 烤干。门禁见 [gates.md](gates.md)。

## 1. 探索

读取 knowledge overview 或指定锚点、目标章节与同级文件；路径不明时读目标层 README/索引。原始资料目录不是本技能输入；solutions、ideas、analysis、features、requirements 等资料先经 docs-extract 写入 overview。按 [overview 增量语义](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义) 核对候选与删除依据；依据未闭合时保留当前章节和 delta，列入确认书未决项。写入 knowledge 时同时读 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md) 与 [modules/knowledge/ontology/model/contracts/governance.md](../../../modules/knowledge/ontology/model/contracts/governance.md)。见 [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。

标准路径中，目标只由 overview 表格的行内副标题链接决定。缺链、断链或手写目标与标准路径不一致时，列入冲突清单并停问。

### 实体依赖与交接

按 [实体事实与章节摘要](../../../modules/knowledge/ontology/model/contracts/governance.md#实体事实与章节摘要) 核对相关实体及本次 delta：

| 情况 | 当前动作 |
| --- | --- |
| 仅解释或引用，ID/属性/关系与实体一致 | 继续当前归档单元，无需 build |
| 实体新增或结构化事实变化（含删除） | 先按 TODO 协议登记拟写章节锚点、目标实体、受影响字段和依据；停止当前单元章节与 overview 写入，保留整行 delta，交 docs-build |
| 实体尚未更新或校验失败 | 保留输入和交接状态；build 失败时保留已验收章节和待办，不以待确认章节替代实体，不清 delta；恢复先核对章节、实体、证据和引用快照，再只处理未完成环节 |
| build 已成功且归属及变更范围经核对 | 重读实体、章节和 overview，核对原授权、受影响引用与文件基线，再接续归档 |

发起方按 [TODO 协议](../../../modules/core/collaboration/contracts/todo.md) 登记交接；已有相关项则续写同一项。交接不自动授权 build 写入。TODO 与确认书中的流程定位不复制进 knowledge 正文。

build 交付实体、台账与导航；archive 接续更新章节与派生摘要，通过本单元检查后才回写 overview。单环节成功只报告局部完成；全链同步核验并获用户确认后按 TODO 勾销。

原始资料目录只经 docs-extract 进入 overview；docs-archive 不直接读取或归档原始资料。

## 2. 确认书

模板见 [archive-template.md](../assets/archive-template.md)。确认书标记「当前阶段：意图澄清」，承载[公共六项](../../../modules/core/collaboration/contracts/clarify.md#公共六项清单)，追加 overview 来源、目标、映射、写入范围、冲突策略、overview 回写策略和方案推荐。

批次确认书收口并取得写前 `C` 后，才进入单元落盘。同范围确认书与有效授权可复用；仅补缺项或重新确认实际变化的范围。

## 3. 写目标章节

提取业务含义，去掉来源噪声；正文服从目标章节体例。来源位置与版本留在确认书/会话预览，不写正文「来源身份」或证据段（[ADR-001](../../../modules/knowledge/instance/contracts/okf.md#来源核对)）；裁决过程留在确认书或冲突清单。

先确认无未解除实体依赖；有则停在交接。保存读取版本。按 [写入与失败保护](gates.md#写入顺序与失败保护) 写当前目标章节。检测到其他编辑先停下核对。

来源实体或章节计划删除时，先核对仍有效的事实依赖，完成替代依据迁移、独立复核或目标事实撤回；未知外库依赖不得报告通过。

| delta | 目标章节 | overview 回写 |
| --- | --- | --- |
| A / U | 并入或更新对应章节 | — 或仅导航的索引壳 |
| D | 先落实删除说明 | — |
| — | 按确认书判断是否补档 | 保持原样 |

## 4. 回写 overview

仅回写确认书允许的 overview 行，保留行内副标题链接；原始材料只读。索引壳只写章节导航，不复制业务正文。目标未成功或实体依赖未解除时禁止回写。

## 5. 烤干与收尾

按 [quality-checklist.md](quality-checklist.md) 验收（含受众差额）。任何未闭合 `HARD`、`SEMANTIC` 或 `POSSIBLE` 冲突仍按未收敛，用户认可影响也不例外。任一步失败保持未收敛；恢复遵守 gates，不得用旧快照覆盖后续编辑。收敛后输出变更摘要，停等动作。

### 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；可开下一章节/行块 |
| `M` | 按反馈修订当前单元 |
| `G` | 深烤当前单元 |
| `S` | 精简当前单元（链 simplify 原则） |
| `F` | 结束本技能回合（不等于剩余意图已批） |

Git 变更只读；未经用户同意不 commit 或 push。
