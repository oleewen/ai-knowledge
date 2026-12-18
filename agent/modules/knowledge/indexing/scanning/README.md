# scanning · 文档扫描（目标态）

> **定位**：只读扫描 `model/ discovery/ filtering/ metadata/ changes/ coverage/ profiles/`；区分仓库根、多个扫描根与输出位置；默认不跟随软链，首期适配 Markdown。
> **边界**：只读发现/读取/分析/排除，不写正文、导航或实体；语义分析证据由调用方提供；不反向依赖领域生产方实现。

## 文件级目标目录树

```text
agent/modules/knowledge/indexing/scanning/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 扫描对象、路径/类型/摘要与快照模型
├── discovery/       # 目录发现与 Git/非 Git 工程识别
├── filtering/       # 默认/Profile/显式规则合并与排除
├── metadata/        # 文件元数据、章节边界与内容摘要
├── changes/         # 提交/暂存/未暂存/未跟踪合并、新旧路径与类型变化
├── coverage/        # 拓扑/结构/精读三级发现、读取、分析、排除与缺口
├── profiles/        # 扫描 Profile 与分层配置
└── tests/           # 软链边界、缓存丢失、未决项、持续变化、基线不推进
```

## 公开输入输出

- 输入：仓库根/多扫描根、输出位置、默认+Profile+显式过滤规则、Git 与非 Git 工作区、可选 Federation 授权范围、可信基线。
- 输出：只读扫描结果、三级覆盖与缺口、排除项、增量/变更快照（本机可重建缓存）、未决项；不把局部扫描当作全库结论。
- 版本：扫描模型/输出格式、Profile、缓存格式独立；基线元数据与快照摘要分离（快照仅存本机）。

## 依赖与独立升级验收

- 依赖 Foundation `common/filesystem`（必选）；按需 `common/git`、`common/markdown`、Federation 公开范围接口。
- 验收：Git/非 Git 支持；软链默认不跟随、显式启用限定范围防环；缺失可信基线时全量/补充基线/中止；收尾复核补扫期间变化；持续变化保留原基线；不推进未完成范围的基线。
