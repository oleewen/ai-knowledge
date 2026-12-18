# prd · 产品需求文档（目标态）

> **定位**：每个 MVP 一份 `PRD-*.md`，父产物 `FEATURE`；十一章为概述、流程、交互、UC、US、模块、规则、数据字典与状态、NFR、AC/NAC、附录。适配交互/服务/平台/数据场景。编排 Skill：`sdx-prd`。

## 文件级目标目录树

```text
agent/modules/sdx/prd/
├── README.md        # 边界、产出、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── inputs/          # Feature/MVP 交接与上游公共契约
├── product/         # 概述与产品范围
├── processes/       # 流程（FLOW 及步骤）
├── interactions/    # 交互场景与交互规格
├── use-cases/       # UC 与 EX
├── stories/         # US（引用 UC；FR↔US 多对多、默认最高优先级）
├── rules/           # 规则、例外与业务限制退回
├── data/            # 数据字典、状态与可选 IR
├── nonfunctional/   # NFR
├── acceptance/      # AC/NAC；GWT 示例与正式验收分离
├── artifacts/prd/   # PRD-*.md 模板与校验
├── traceability/    # FT/FR/BR/NFR → FLOW/UC/US/EX/AC/NAC
├── handoff/         # 向架构/详设/测试的交接条件
├── profiles/        # 按场景/层 Profile
└── tests/           # 十一章、编号、引用完整性、退回条件、AC/NAC 可测
```

## 公开输入输出与约束

- 继承 FT/FR/BR/NFR；稳定标识 `FLOW` 及步骤、`UC`、`US`、`EX`、可选 `IR`、`AC`、`NAC`；US 引用 UC，反向派生；FR 与 US 多对多，默认取最高优先级。
- GWT 示例与正式验收分开；新增业务限制退回 Feature；分别向架构、详设、测试交接（必需/条件/可选/等价输入与未决项）。
- 模板、规范、字段与局部只读校验归本包；Skill 负责交互、授权和编排。

## 依赖与独立升级验收

- 依赖 `shared` 公开契约并消费 `feature` 公开产物；不依赖 Skill/`dev/`、下游实现。
- 验收：每 MVP 一份、结构/编号/追溯一致；AC/NAC 逐项可关联用例；稳定编号不重排或复用。
