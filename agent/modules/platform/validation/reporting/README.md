# validation/reporting · 报告与比较（目标态）

> **定位**：仅需 Contracts 及所用基础能力，离线消费标准校验结果；公开 `validation-report formats/render/export/compare`；稳定排序、筛选、合并只影响展示，保留原始结论、计数、来源与未完成范围。
> **边界**：不改变校验结论；不执行检查；不替代领域事实核验。

## 文件级目标目录树

```text
agent/modules/platform/validation/reporting/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── inputs/          # 标准结果输入与兼容
├── views/           # 人读展示模型；JSON 遵循标准契约
├── selection/       # 筛选/排序/合并（只影响展示）
├── formats/terminal/# 终端输出
├── formats/json/    # 标准 JSON
├── formats/markdown/# 七章 Markdown 报告（复用 Writing 模板）
├── formats/html/    # 可选、自包含、离线筛选折叠、安全转义
├── profiles/        # compact/standard/detailed 展示档案
├── privacy/         # 最小披露：路径、凭证、正文脱敏
├── output/          # 默认标准输出；显式导出文件
└── tests/           # 展示不改变结论、稳定排序、隐私、格式与历史比较
```

## Markdown 七章与比较

- Markdown 七章：结论、范围、统计、失败诊断、未完成与覆盖缺口、执行基线、附录。
- 复用 Writing 报告模板；HTML 可选、自包含、离线筛选折叠并安全转义；人读与机器输出均按最小披露保护路径/凭证/正文；默认标准输出，显式导出文件。
- 离线比较按规则/目标/断言比较新增、已解决、持续、状态与覆盖变化；未复查不得标为已解决，不可比项单列；筛选不得改变原判定。

## 依赖与验收

- 仅依赖 `contracts` 与所用基础能力（按需 Writing 模板、Foundation 文件）；不依赖 engine、领域实现或 Skill。
- 验收：离线消费标准结果；JSON 契约稳定；Markdown 七章完整；筛选/脱敏不改变结论；HTML 安全转义；比较可复现历史差异。

## 公开输入输出

- 输入：标准校验结果（含原始结论/计数/来源/覆盖/未完成范围）、展示 Profile（compact/standard/detailed）、筛选/排序/脱敏/导出参数、历史结果（比较用）。
- 输出：终端/JSON/Markdown（七章）/可选 HTML 报告、显式导出文件与历史对比结果（新增/已解决/持续/不可比项）；筛选与脱敏只影响展示，不改变原判定；未复查不得标为已解决。
