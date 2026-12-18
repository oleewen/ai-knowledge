# testing · 测试设计与验收（目标态）

> **定位**：每系统/应用每 MVP 一份 `TDD-*.md`，以 PRD 为父，按需消费 ASD/FUNCTION/DSD 与基线；缺详设时限需求覆盖并列出盲区。六章：概述、用例、数据、环境、就绪与覆盖、自动化、附录。编排 Skill：`sdx-test`。

## 文件级目标目录树

```text
agent/modules/sdx/testing/
├── README.md          # 边界、产出、目录树与验收
├── manifest.yaml      # 身份/版本/公开导出（目标态）
├── inputs/            # PRD/DSD/ASD/FUNCTION/基线输入
├── strategy/          # 测试策略与风险
├── methods/           # 独立于层级/类型的方法（functional/interfaces/rules/exceptions/performance/security/consistency/compatibility）
├── cases/             # TC（含动作与断言）、model/functional/interfaces/rules/exceptions/performance/security/consistency/compatibility
├── regression/        # impact/selection/suites（框架无关）
├── data/              # 测试数据与夹具映射
├── environments/      # 环境矩阵
├── coverage/          # 设计覆盖/执行率/通过率、分母、排除与盲区
├── readiness/         # 设计就绪/执行就绪/退出/发布审批独立判定
├── automation/        # 自动化与外部执行结果（passed/failed/blocked/not-run/skipped/error）
├── artifacts/tdd/     # TDD 模板与校验（可拆 test-assets）
├── traceability/      # TC → AC/NAC/FR/US
├── profiles/          # 系统/应用层 Profile
└── tests/             # 六章、编号、AC/NAC 追溯、盲区/分母、就绪分离
```

## 公开输入输出与约束

- 稳定 TC 及 `API/BR/EX/PERF/SEC/CONS/COMPAT` 分类，兼容旧 `REG`；逐项追溯 AC/NAC；用例必须具备动作与断言，可按风险合并验证。
- 回归套件复用用例，与脚本多对多映射，显式导出框架无关数据；测试方法独立于层级与类型。
- 区分需求/验收/实现设计覆盖、执行率、通过率，注明分母与排除；零分母记不适用；阈值按 Profile 采纳 Engineering。
- 外部执行结果关联设计/需求/构建/环境基线；保留 `passed/failed/blocked/not-run/skipped/error`；区分设计就绪、执行就绪、退出条件和发布审批，例外不改变结果；产品执行证据、Skill 评测与研发回归分别管理。
- 模板/规范/字段/局部校验归本包；Skill 负责交互授权与编排。

## 依赖与独立升级验收

- 依赖 `shared`；按需消费 `architecture`/`design` 与 `prd`；不依赖 Skill/`dev/`；不直接产出自动化代码。
- 验收：六章与稳定编号；AC/NAC↔用例可追溯；覆盖/执行/通过率分母清楚；缺详设限制需求覆盖并列盲区；就绪判定独立。
