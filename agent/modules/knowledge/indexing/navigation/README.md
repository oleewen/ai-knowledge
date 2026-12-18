# navigation · 导航渲染与增量（目标态）

> **定位**：`model/ providers/ organization/ templates/ profiles/ rendering/ incremental/`；分离文档、章节、条目、链接与片段模型；用稳定身份归并扫描数据、已核实语义与领域贡献；纯渲染可独立运行。
> **边界**：按 Profile 渲染并对照预期全集，核对缺失、多余、重复、路径与视角；新文档生成完整骨架，存量文档只局部更新已声明区域；不反向依赖领域生产方实现。

## 文件级目标目录树

```text
agent/modules/knowledge/indexing/navigation/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 文档/章节/条目/链接/片段模型与稳定身份
├── providers/       # 扫描数据、语义、领域贡献归并（公开契约）
├── organization/    # 分组、排序、路径与引用边界
├── templates/       # 通用仓库/文档目录/元库根/四层指南与可嵌入片段
├── profiles/        # Profile 决定范围、分组、排序与引用边界
├── rendering/       # 纯渲染（Markdown 链接规则）
├── incremental/     # 局部更新、锚点保留、基线元数据与预期全集核对
└── tests/           # 纯渲染独立、缺失/多余/重复/路径/视角核对、索引锚点保留
```

## 公开输入输出与模板归属

- 输入：扫描结果、已核实语义与领域贡献（经公开 provider 契约）、模板/Profile、预期实体/视角全集、既有文档（只局部更新已声明区域）。
- 输出：生成/更新的导航骨架、链接、索引区块、`sdx-indexing:indexing_finished_ms` 锚点与 `indexing:baseline:v1` 元数据（范围、策略摘要、适用 Git 版本与快照摘要）；对照预期集合报告缺失、多余、重复与覆盖缺口。
- 模板归属：通用仓库、文档目录、元库根与四层知识库模板与可嵌入片段由 Navigation 维护；README/AGENTS 的正式入口文档体例由 Writing `formats/entrypoints` 定义，INDEX 模板与可嵌入导航片段归 Navigation；局部区块更新由 Blocks 执行。
- 业务层指南按本层知识引用规则生成链接；元库根显式选用 Profile；正文仅保留最终结构。

## 依赖与独立升级验收

- 纯渲染可独立运行；按需消费 `scanning`、`blocks`、Federation 与 `foundation/common/markdown` 的公开接口；不反向依赖领域生产实现或 Skill。
- 验收：新文档完整骨架、存量文档仅局部更新已声明区域；Profile 决定范围/分组/排序/引用边界；锚点与基线元数据在复核通过后才更新；Build 单独实体块更新不推进扫描基线。
