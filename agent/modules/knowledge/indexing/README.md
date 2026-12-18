# Indexing 导航与索引（3 包，目标态）

> **定位**：文档扫描、导航生成与受管区块更新；分开表达发现、读取、分析与排除范围。3 个独立发布包：`scanning`、`navigation`、`blocks`。
> **边界**：`indexing/` 根为导航目录不计数；只更新声明受管区域、保护人工正文；完整范围收尾复核后才推进扫描基线，局部导航更新不得代替全量验收。

## 独立包与依赖矩阵

| 包 | 职责 | 直接依赖 |
| --- | --- | --- |
| `scanning` | 只读扫描：仓库根/多扫描根/输出位置；拓扑/结构/精读三级；发现、读取、分析、排除与覆盖缺口；扫描基线与本机可重建缓存；Git 与非 Git 工程 | `foundation/common/filesystem`（必选）；按需 `common/git`、`common/markdown`、Federation 公开范围接口；不依赖领域生产方实现 |
| `navigation` | 模型/贡献者/组织/模板/Profile/渲染/增量：文档/章节/条目/链接/片段模型；按 Profile 渲染并对照预期全集；维护导航输出与基线元数据 `indexing:baseline:v1` + 文内 `sdx-indexing:indexing_finished_ms` 锚点 | 纯渲染可独立；按需消费 `scanning`、`blocks`、Federation 与 `foundation/common/markdown`；不反向依赖领域生产方 |
| `blocks` | 受管区块/单点锚点：model/markers/ownership/resolution/planning/execution/validation；声明命名空间、稳定区块名、容器、允许操作与兼容标记；解析有效正文并保护块外字节、其他锚点、代码示例与换行方式 | 仅依赖 Foundation `common/markdown` 与 `common/filesystem`；默认 Python API 调用；内存变换与文件写入分离 |

> 依赖方向：`blocks` 与 `scanning` 不依赖 `navigation`；`navigation` 消费公开扫描数据/贡献/区块接口；任何模块不得反向依赖领域生产实现（Authoring/Instance 等）或 Skill。

## 文件级目标目录树

```text
agent/modules/knowledge/indexing/
├── README.md            # 能力导航、依赖矩阵与交接契约
├── scanning/            # [1/3] model/discovery/filtering/metadata/changes/coverage/profiles
├── navigation/          # [2/3] model/providers/organization/templates/profiles/rendering/incremental
├── blocks/              # [3/3] model/markers/ownership/resolution/planning/execution/validation
└── contracts/           # 现有索引/扫描/区块契约（已落地）
```

## 覆盖范围与基线

- 扫描按拓扑、结构、精读三级分别报告发现、读取、分析、排除与缺口；语义分析证据由调用方提供；默认不跟随软链（显式启用时限定范围并防环）；支持 Git（合并基线后提交/暂存/未暂存/未跟踪变化，保留新旧路径/类型变化/未决项）与非 Git 工程。
- 缺失可信基线时提供全量、补充基线或中止选项；收尾复核并补扫期间变化；来源持续变化时保留原基线。
- 文内保留 `sdx-indexing:indexing_finished_ms`，与版本化 `indexing:baseline:v1` 元数据一起更新（记录范围、策略摘要、适用 Git 版本与快照摘要）；详细快照仅存本机。
- 正文、覆盖、链接、受管区块及并发复核通过后才推进基线；局部成功不推进未完成范围；Build 单独更新实体块不推进扫描基线。

## 交接与验收

- Build 提供已归档实体完整身份、标题、视角、路径与覆盖范围；Navigation 按 Profile 渲染并对照预期集合，核对缺失、多余、重复、路径与视角；预期全集核对通过后经 Blocks 更新。
- 交替运行 Build 与 Indexing 时相互保留内容；回归验证实体块不得越过 `### 3.3` 吞掉人工正文；无标记导航段初始化不得丢失完成锚点。
- 隔离验收：仅扫描、仅渲染、仅区块更新与完整导航；覆盖 Git/非 Git、缓存丢失、历史格式、部分失败和幂等性；可点击链接仅指向现存契约文件。
