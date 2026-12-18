# shared · 交付公共契约（目标态）

> **定位**：所有 SDX 阶段共享的身份（IDEA-ID/产物 ID）、产物注册与版本、路径布局、生命周期、追溯、交接与 Profile；模型独立于 Markdown。现行契约见 [contracts/identity.md](contracts/identity.md)。
> **边界**：各阶段包消费本包公共契约并定义专有命名；不依赖具体阶段或 Skill。

## 文件级目标目录树

```text
agent/modules/sdx/shared/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出/依赖（目标态）
├── identity/        # IDEA-ID（{YYMMDD}-{slug}）、产物注册与身份命名空间
├── artifacts/       # 产物注册、版本与直接引用/摘要
├── layout/          # 阶段目录与产物路径布局
├── lifecycle/       # 会话确认、产物审批（draft/review/approved/superseded/withdrawn）
├── traceability/    # 追溯图、覆盖矩阵与反向影响
├── handoff/         # 交接输入/输出就绪判定与适配
├── profiles/        # SDX Profile 与合并
├── contracts/       # 现有契约（identity.md）
└── tests/           # 身份、路径、审批/基线、追溯与等价输入
```

## 公开输入输出与边界

- 输入：阶段产物声明、直接引用、状态与审批记录、基线快照、交接目标。
- 输出：规范化的产物身份/版本/摘要、追溯图与反向影响、交接就绪与缺口；不替阶段决定业务语义。
- 规则：知识库 IDEA-ID 用 `{YYMMDD}-{slug}`；领域与 ADR 独立编号；Analysis 与 Feature 同链；PRD 起含 FUNCTION 显式 `mvp_phase: MVP-{N}`（N 正整数）。
- 审批与基线分离：draft/review/approved/superseded/withdrawn；基线 valid/stale/unverified，变化时重审受影响范围、不自动改写状态；区分必需/条件/可选/等价输入。
- 各产物只维护直接引用，按需派生追溯图、覆盖矩阵与反向影响。

## 依赖与独立升级验收

- 无运行依赖（纯契约）；不依赖具体阶段包、Skill 或 `dev/`。
- 验收：身份/路径规则可校验；状态与引用一致；交付物传输与基线变化影响可解释；可点击链接仅指向现存 `contracts/identity.md`。
