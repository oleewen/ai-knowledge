# exchange · 标准实体交换（目标态）

> **定位**：复用 Document 逻辑字段，声明式映射仅维护交换差异；单向导出标准实体批次，预留导入契约。Skill 组合 Instance 与 Federation 的结果。
> **边界**：不反向依赖 Federation；不含领域语义；批次格式与 Model 契约一致。

## 文件级目标目录树

```text
agent/modules/knowledge/instance/exchange/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── mapping/         # 逻辑字段 → 标准交换字段的声明式映射
├── export/          # 内存批次与标准目录导出（manifest/models/entities/sources/contents）
├── import/          # 导入契约预留（不默认启用）
└── validation/      # 批次一致性、来源、模型摘要与覆盖范围校验
```

## 公开输入输出

- 输入：Document 逻辑字段、实体/关系/内容/来源、模型摘要与覆盖范围（可与 Federation 已解析引用组合，但本包不直接读取联邦清单）。
- 输出：标准实体批次：`manifest.json`、`models.json`、`entities.jsonl`、`sources.jsonl`、可选 `contents.jsonl`；保留显式类型、关系、正文区块、来源、模型摘要及覆盖范围（内存或标准目录两种形态）。
- 版本：批次数据格式版本独立；导出保留模型契约版本与摘要，导入需显式声明支持范围。

## 依赖与独立升级验收

- 依赖 `document` 与 Model 公开契约；不依赖 Federation/Engine/Storage/Query/Skill/`dev/`。
- 验收：导出批次往返保真、模型/来源/未解析项齐全；批次一致性与覆盖范围可核验；导入契约预留且未验证不默认启用。
- 可点击链接只指向现存文件。
