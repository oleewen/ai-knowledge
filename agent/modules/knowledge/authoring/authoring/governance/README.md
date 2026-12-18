# governance · 事实治理与冲突核验（目标态）

> **定位**：候选事实表达（主体/谓词/值/范围/来源/操作）、确定性检测与语义核验、冲突裁决、写入授权门禁与 Profile 组合；不持有实体正文与文档布局。
> **边界**：事实变更须 PASS + 有效写入授权；CONFLICT、UNVERIFIED 阻断；非事实修正须以差异证明 `NOT_APPLICABLE`。现行规则见 [write-as-fact.md](../../contracts/write-as-fact.md)。

## 文件级目标目录树

```text
agent/modules/knowledge/authoring/authoring/governance/
├── README.md        # 边界、目录树、接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── sources/         # 来源证据、定位与变化检测
├── facts/           # 候选事实模型、谓词/值/范围/操作
├── conflicts/       # HARD / SEMANTIC / POSSIBLE 冲突检测
├── verification/    # 确定性+语义核验、裁决与重扫
├── profiles/        # 知识库/领域 Profile：事实优先级与核验范围
└── tests/           # PASS/CONFLICT/UNVERIFIED/NOT_APPLICABLE、来源变化重扫
```

## 公开输入输出

- 输入：候选事实集、来源定位/版本/摘要、领域 Model 契约与 Profile 组合、核验范围与操作者授权。
- 输出：核验结论（PASS/CONFLICT/UNVERIFIED/NOT_APPLICABLE）、冲突与证据定位、可写范围；写事实时返回可审计的治理结果供 Overview/Handoff 复核。
- 版本：包版本、Profile 版本与事实/来源格式版本分开；来源变化触发复核，裁决后重扫。

## 依赖与独立升级验收

- 只依赖领域 Model 契约与 Profile 组合；不依赖 Overview/Handoff 实现（可被其调用）；不依赖 Skill/`dev/`。
- 验收：覆盖 HARD/SEMANTIC/POSSIBLE 冲突；PASS+授权才允许写入；CONFLICT/UNVERIFIED 阻断并指出检查项/原因；非事实差异证明 `NOT_APPLICABLE`；来源变化重扫；所有权核验结果可由调用方复核或重算。
