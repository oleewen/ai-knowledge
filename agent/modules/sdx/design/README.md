# design · 应用级详细设计（目标态）

> **定位**：每应用每 MVP 一份 `DSD-*.md`，三章（目标与基线、详细设计、附录与交接）；允许绑定多份 FUNCTION，核验归属与摘要；缺少 FUNCTION 时仅可分析、ASD 不得替代 FUNCTION。编排 Skill：`sdx-design`。

## 文件级目标目录树

```text
agent/modules/sdx/design/
├── README.md              # 边界、产出、目录树与验收
├── manifest.yaml          # 身份/版本/公开导出（目标态）
├── inputs/                # 绑定 FUNCTION 并核对来源与基线
│   ├── requirements/      # PRD/AC/NAC 交接
│   ├── specifications/    # FUNCTION 绑定（多份；身份/归属/摘要）
│   ├── knowledge/         # 适用知识/约束
│   ├── codebase/          # 现状实现与基线
│   └── baselines/         # 设计基线与快照
├── structure/             # 包/模块/分层结构
├── interfaces/            # 内部/外部接口与契约引用
├── domain/                # 领域模型与一致性
├── data/                  # DDL/数据流/状态/事务
├── consistency/           # 幂等/并发/补偿/缓存
├── quality/               # 性能/安全/韧性/可观测性
├── implementation/        # 实现要点（不复制外部契约）
├── decisions/             # 经 Decision 的持久决策
├── artifacts/dsd/         # DSD 模板与校验
├── traceability/          # DD/CMP/API/LOGIC/EVENT/JOB/TBL/CFG 追溯
├── handoff/               # 编码/测试交接（分别判定就绪）
├── profiles/              # 技术栈 Profile（按需启用 Engineering）
└── tests/                 # 缺 FUNCTION 阻断、多规约绑定、摘要/基线、追溯
```

## 公开输入输出与约束

- DSD 三章固定；DD/CMP/API/LOGIC/EVENT/JOB/TBL/CFG 追溯上游；覆盖状态、DDL、缓存、事务、并发、幂等、补偿、性能、安全、韧性、可观测性与上线。
- `design-assets` 按需补充实现细节；外部契约仅引用不复制；按技术栈启用 Engineering 规范；编码与测试分别判定就绪。
- 消费 Architecture 的 FUNCTION 契约并可经公开接口查询；不扩大 FUNCTION 范围；多份 FUNCTION 逐份核验归属/摘要；兼容读取旧单父引用并报告缺口。

## 依赖与独立升级验收

- 依赖 `shared` 公共契约并消费 `architecture`（FUNCTION）与 `prd` 公开产物；按需消费 Engineering；不依赖 Skill/`dev/`。
- 验收：缺 FUNCTION 禁止正式交付；多份 FUNCTION 绑定与漂移/不可读阻断；外部契约不复制；编码/测试就绪分开；稳定 ID 不复用。
