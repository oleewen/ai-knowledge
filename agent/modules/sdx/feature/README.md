# feature · 特性与需求分解（目标态）

> **定位**：承接同链已确认 Analysis；`FEATURE-*.md` 六章（背景、功能、非功能、MVP 计划、依赖风险、附录）；每项 FR 可独立验证，已承诺项唯一分配 MVP，延期/排除显式登记。编排 Skill：`sdx-feature`。

## 文件级目标目录树

```text
agent/modules/sdx/feature/
├── README.md              # 边界、产出、目录树与验收
├── manifest.yaml          # 身份/版本/公开导出（目标态）
├── inputs/                # 已确认 Analysis/方案输入
├── capabilities/          # 业务能力与模块归属
├── requirements/          # FR、BR、NFR 与追溯关系
│   ├── functional/        # FR（≥三位编号、可验证、唯一模块/里程碑）
│   ├── rules/             # BR（随 FR，共用规则仅在 §2.2 定义一次）
│   ├── nonfunctional/     # NFR
│   └── acceptance/        # 验收目标占位（AC 正式归 PRD）
├── prioritization/        # 规则优先级 vs P0–P3 交付优先级
├── dependencies/          # MVP 硬依赖无环派生（§4.3）
├── planning/              # MVP 分配（已承诺 FR 唯一分配）与里程碑
├── risks/                 # 依赖与风险
├── artifacts/feature/     # FEATURE-*.md 模板与校验
├── traceability/          # FR/BR/NFR → 目标/里程碑
├── handoff/               # 逐 MVP 交接目标/范围/优先级/依赖/排除
├── profiles/              # 系统/应用层 Profile
└── tests/                 # 六章、编号、唯一分配、硬依赖无环、延期/排除
```

## 公开输入输出与约束

- FT 可选；FT/FR/BR/NFR 至少三位编号；每项 FR 可独立验证，归一个业务模块与原始里程碑；已承诺项唯一分配 MVP，可跨里程碑组合；延期与排除显式登记。
- Feature 专属 BR 随 FR；共用规则只在 §2.2 定义一次；区分规则优先级和 P0–P3 交付优先级。
- §4.1 为分配依据，核对 §4.2 明细，§4.3 从 FR 派生无环 MVP 硬依赖；逐 MVP 输出交接目标、FR/BR/NFR 范围、优先级、依赖与排除项。
- 模板/规范/字段/局部校验归本包；Skill 负责交互授权与编排。

## 依赖与独立升级验收

- 依赖 `shared` 公开契约及已确认 Analysis 公开产物；不依赖 Skill/`dev/`。
- 验收：FR 可独立验证；已承诺 FR 唯一分配 MVP；硬依赖无环；延期/排除显式；稳定编号不复用。
