# 知识库层目录模板

模板由当前知识库的目录职责决定；选用 `assets/index-guide-templates/` 中对应文件，不另设兼容骨架。

## 模板选择

| 当前知识库 | 模板 | 结构 |
| --- | --- | --- |
| 元库根 | [root.md](../assets/index-guide-templates/root.md) | 概览与入口 / 目录结构 / 四层知识库 / Agent 资源 / 工具链与验证 / 索引边界 |
| `application` | [application.md](../assets/index-guide-templates/application.md) | 概览 / 目录结构 / 知识视角 / 需求与设计 / ADR / 索引边界 |
| `system` | [system.md](../assets/index-guide-templates/system.md) | 概览 / 目录结构 / 知识视角 / 需求与设计 / 应用槽位 / ADR / 索引边界 |
| `solution` | [solution.md](../assets/index-guide-templates/solution.md) | 概览 / 目录结构 / 知识视角 / 解决方案资产 / 系统槽位 / ADR / 索引边界 |
| `company` | [company.md](../assets/index-guide-templates/company.md) | 概览 / 目录结构 / 知识视角 / 领域架构 / 解决方案槽位 / ADR / 索引边界 |

选择以当前知识库上下文的 `KNOWLEDGE_TYPE` 为准。元库根与四层是五个独立单元；不得自动串联写入。无法确定类型时停止，不猜模板。

## 共同契约

- 保留 frontmatter、`okf:begin/end` 佐证块和 `docs-build:entity-index:begin/end`；`okf` 块由 docs-okf build 维护，本技能只原样保留。
- 知识库指南的 Markdown 链接只指向本层 `knowledge/**`。
- 非 `knowledge/**` 目录只写职责与入口名称，不写链接或路径字面量。
- 隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入目录事实。
- 无内容写 `[未索引]` 并说明原因。
- 最后更新日期跟随本轮日期；完成锚点只在正文与链接验证通过后写入。

## 目录内容

- 目录结构：顶层职责 + 知识树 + 层特有目录。
- 知识视角：五视角入口 + `docs-build` 实体块 + 维护边界。
- 层特有内容：需求、解决方案、领域架构、槽位或 ADR。
- 索引边界：覆盖范围、排除列表与维护规则。

## 维护

- 目录职责、实体层级、阶段材料或槽位变化时更新对应模板。
- 模板更新后，重生成当前层指南并验证链接、受管块与锚点。
- 不为对齐其他层而删除本层真实目录或事实。
