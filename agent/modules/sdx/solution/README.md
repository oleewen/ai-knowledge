# solution · 解决方案与版本链（目标态）

> **定位**：`SOLUTION-*.md` 七章（背景目标、范围约束、影响冲突、方案比较与业务架构、风险决策、试点验收与交接、附录）；维护方案系列、版本链、交付包、演进与迁移；编排 Skill：`sdx-solution`。

## 文件级目标目录树

```text
agent/modules/sdx/solution/
├── README.md                  # 边界、产出、目录树与验收
├── manifest.yaml              # 身份/版本/公开导出（目标态）
├── model/                     # Solution 系列、版本链与交付包模型
├── inputs/                    # 业务领域/需求/系统输入
├── methods/                   # 选择/比较/权衡方法
├── business-architecture/     # capabilities/product-lines/systems/interactions/data-ownership
├── delivery/                  # packages/milestones/rollout/acceptance
├── artifacts/solution/        # SOLUTION-*.md 模板与校验
├── evolution/                 # lineage/inheritance/comparison/migration
├── traceability/              # 价值链、能力、系统与交付追溯
├── handoff/                   # 向 Analysis 的多链交接
├── profiles/                  # 解决方案层 Profile
└── tests/                     # 七章、系列版本、交付包、单后继无环、交接
```

## 公开输入输出与约束

- Solution 系列标识独立于 `SLN`；每版有独立 IDEA-ID 与完整正文；`parent` 仅指前版，单后继、无环、无断链，历史版本保持不变。
- 区分最新草稿与生效版本；交付包可交给多个 Analysis，独立于 MVP 与需求链编号。
- 七章内容固定；区分提议与已核实关系，复用 SYS，核对 `PL→BL→BSD-L1`、`BSD-L2→BSD-L1`、`TS→TPL`。
- 模板、规范、字段与局部只读校验归本包；Skill 负责授权和编排。

## 依赖与独立升级验收

- 依赖 `shared` 公开契约；必要时消费领域/系统公开产物；不依赖 Skill/`dev/`。
- 验收：系列版本链与历史不可变；一个方案可交多条需求链；七章与关系引用可校验；稳定编号不复用。
