# architecture · 架构设计与功能规约（目标态）

> **定位**：`ASD-*.md` 三章（概述与 DD、视图与演进、分配与规约交接）与 `FUNCTION-*.md` 六章（范围归属、业务语义、FR/US/NFR、UC/EX 协作、接口事件数据与重试契约、AC/NAC 验收交接）。**每份正式 ASD 至少包含一份 FUNCTION，单服务同样适用。** 目标入口 `sdx-architecture` 负责 ASD 分配与设计快照，`sdx-function-spec` 依此编写 FUNCTION。现行契约见 [contracts/central-spec.md](contracts/central-spec.md)。

## 文件级目标目录树

```text
agent/modules/sdx/architecture/
├── README.md              # 边界、产出、目录树与验收
├── manifest.yaml          # 身份/版本/公开导出（目标态）
├── inputs/                # PRD/MVP 交接、上游产物
├── drivers/               # 驱动因素（范围/质量/合规）
├── decomposition/         # 领域分解与模块边界
├── views/                 # context/logical/domain/interaction/integration/data/deployment/security/operations/diagrams
├── specifications/        # model/identity/allocation/contracts/publication/consumption/evolution/validation
├── decisions/             # 架构决策与经 Decision 的 ADR 关联
├── rollout/               # 上线/迁移/演进
├── artifacts/asd/         # ASD 模板与校验
├── artifacts/function/    # FUNCTION 模板与校验（按 APP 分配、可 MS/标签拆分）
├── traceability/          # FR → 主责/参与方/提供方/消费方
├── handoff/               # 向 Design/Testing 的交接（含规约来源/摘要/漂移）
├── profiles/              # 系统联邦/应用本地 Profile
└── tests/                 # 至少一份 FUNCTION、唯一提供方、漂移阻断、多规约
```

## 公开输入输出与约束

- **每份正式 ASD 必须至少有一份 FUNCTION（单服务同样必选）**；FUNCTION 以 ASD 为父、ASD 以 PRD 为父；按 APP 分配，可按 MS 与规约标签拆分；逐份核对元数据归属。
- ASD 明确各 FR 的主责、参与方、提供方及消费方；对外字段、错误和兼容性由唯一提供方定义；可指定 OpenAPI、AsyncAPI 或 IDL 为机器契约真源。
- ASD 与 FUNCTION 独立版本；单独计算 ASD 设计基线避免循环摘要，另验完整快照；优先显式指定来源，再由 Federation 定位；只读消费原件，不复制或隐式操作 Git；记录各来源身份、归属、URI、时间、SHA-256、发布与链接状态；允许已确认的未提交快照；区分编辑/兼容/破坏/重新分配，漂移或不可读阻断受影响交接；旧版缺 FUNCTION 仅供只读分析。
- 单服务无 FUNCTION 明确阻断；ASD 不得替代 FUNCTION；功能规约的 `FUNCTION-{IDEA-ID}-{N}-<归属标签>.md` 落 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/`，归属标签由可读 APP/MS 实体动态派生。

## 依赖与独立升级验收

- 依赖 `shared` 公共契约并消费 `prd` 产物；经 Federation 公开接口定位来源；不依赖 Skill/`dev/`、Tests/Design 实现。
- 验收：正式 ASD 必有 ≥1 FUNCTION；缺少规约时阻断正式交付；独立版本与基线；来源/摘要漂移与不可读阻断；旧版缺 FUNCTION 只读分析。
