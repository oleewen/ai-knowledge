# 核心概念（sdx-architect）

## IDEA-ID 与身份

沿用上游 IDEA-ID；定义见 [sdx-analysis：IDEA-ID](../../sdx-analysis/references/core-concepts.md#idea-id)。

| 项目 | 对应值 |
| --- | --- |
| 直接上游 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/PRD-{IDEA-ID}-{N}.md` |
| ASD 路径 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/ASD-{IDEA-ID}-{N}.md` |
| `id` | `ASD-{IDEA-ID}-{N}`，与文件名一致 |
| `parent` | `PRD-{IDEA-ID}-{N}` |
| `mvp_phase` | `MVP-{N}`，与目录及 PRD 阶段一致 |
| 可选功能规约 | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/FUNCTION-{IDEA-ID}-{N}-{APP}-{MS}.md` |

`N` 为正整数。`{APP}` / `{MS}` 的归属标签可含连字符、允许省略/前缀去重；反解规则见 [命名规范](../../../modules/knowledge/instance/contracts/identity.md)。从 ASD 引用功能规约用 `specs/…`（同在 `MVP-{N}/` 下）；不要写成 `../specs/` 或 `../../../specs/`。

## KNOWLEDGE_TYPE 与 ASD / DSD

读取 `.docsconfig` 的 `KNOWLEDGE_TYPE`，在创建产物前确定层级。布局真源见 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md)。

| `KNOWLEDGE_TYPE` | ASD | DSD / 落地 |
| --- | --- | --- |
| `application` 或未设置 | `§1-§3` 完整 | 应用库 `DSD-*.md`；可选功能规约见上表 |
| `system` | `§1-§3` 联邦概要 | 本库不落 DSD；详设 → 应用库 `/sdx-design` |
| `solution` | 本层不写 ASD | 方案用 `sdx-solution`；ASD/PRD 落实际系统库 |
| `company` | 本层不写 ASD | 域架构用 `sdx-domains`；不直拆系统 PRD |

未知值或配置与用户所述层级冲突，先核实；不擅改配置或跨库写入。

### 联邦概要要点

仅适用于 `system`：§1 追溯 PRD 及已读上游；§2 说明能力归属、服务边界、变更方向与上下游；§3 给出规约摘要及下游承接。可用 [承接表片段](../assets/asd-stub-sections-federated.md)，不展开应用实现。模式只改变内容粒度，不改变 [当前段推进协议](gates.md)。

## 写作判断

ASD 回答边界、取舍与承接，不回答类方法与完整 OpenAPI/DDL。写法采用共享 [精简原则](../../../modules/core/writing/contracts/simplify.md) 与 [质量清单受众要点](quality-checklist.md)。

| 原则 | 执行方式 |
| --- | --- |
| PRD 同链 | 以已共识 PRD 为范围；ANALYSIS/overview 仅引用已核实材料 |
| 证据优先 | DD、服务变更与规约摘要可追溯；冲突标待澄清，不补造 |
| 架构表达 | 写边界、依赖、协议约定与影响；实现字段交 DSD |
| 按需加载 | 只读本段相关 PRD、上游与 knowledge |
| 模板稳定 | 保留三章及必需小节；不适用说明理由，未完成标待补充 |
