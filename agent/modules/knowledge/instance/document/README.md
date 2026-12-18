# document · 文档表达与无损读写（目标态）

> **定位**：分离逻辑实体、文档表达与原文快照；提供 OKF 统一分类与阅读入口、四层布局、Profile 与局部无损读写。现有契约见 [okf.md](../contracts/okf.md)、[overview.md](../contracts/overview.md)、[profile.md](../contracts/profile.md)、[storage.md](../contracts/storage.md)。

## 文件级目标目录树

```text
agent/modules/knowledge/instance/document/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── model/           # 逻辑实体与客户端侧结构
├── formats/markdown/# Markdown 解析/序列化适配（复用 foundation markdown）
├── standards/okf/   # OKF 分类与阅读入口
├── profiles/        # 视角/字段 Profile（ontology.properties 映射）
├── layout/          # 四层存储布局（独立版本）
├── repository/      # 定位、原文快照、变更预览与无损写入（经 Foundation 原子替换）
└── validation/      # 结构/身份/Profile 只读校验
```

## Profile 与变更语义

- Profile 登记 `ontology.properties`，按生效模型适配命名空间限定的属性和关系；已有类型只追加可选属性，必填扩展使用子类型。
- 用不可变快照和变更集预览差异；默认局部无损修改，新建或显式重写时完整序列化；写前核对基线、结构与身份。
- 写入仅通过 Foundation 公开原子替换接口；文件级操作失败保留原文件。
- 向 Archive/Build/Merge/Revise 提供知识章节表达、锚点定位、局部变更预览与无损读写接口；归档/业务语义归 Authoring。
- 不反向依赖 Federation；跨库改写由 Federation 规划后调用本包局部写入接口。

## 依赖与独立升级验收

- 依赖 `identity` 与 Model 公开契约；按需调用 Foundation Filesystem（原子替换）与 Markdown 解析；不依赖 Engine/Storage/Query/Federation。
- 版本：包、OKF、Profile、布局分别管理版本；保留已发布 v2 契约，按兼容性判定新增版本或代际。
- 验收：OKF 分类与阅读入口；同名消歧/身份路径分离；读写往返与基线冲突保护；扩展属性保真；单文件原子替换与失败回退；不安装引擎也可读写实例。

## 公开输入输出

- 输入：逻辑实体/文档内容、原文快照、基线/快照、实体类型与 Profile/`ontology.properties`、定位/锚点与授权。
- 输出：OKF 分类与阅读入口、规范化文档/章节表达、局部变更预览（不可变快照+变更集）、无损写入结果或显式全量重写、验证诊断；失败保留原文件，经 Foundation 原子替换。
