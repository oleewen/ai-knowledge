# domains · 业务领域规划（目标态）

> **定位**：管理候选划分、正式业务实体绑定与领域总览/详细文档。产物：`DOMAIN-MAP.md`（总览价值链与领域）、`DOMAIN-{BD-ID}.md`（六章：定位、价值链、子域与能力、范围、协作、产品线）。目标编排入口为 `sdx-domain-division`。

## 文件级目标目录树

```text
agent/modules/sdx/domains/
├── README.md              # 边界、产出、目录树与验收
├── manifest.yaml          # 身份/版本/公开导出（目标态）
├── model/                 # 领域、候选划分、绑定与关系模型
├── inputs/                # 上游要求/方案/证据输入适配
├── methods/               # 划分、递归拆分、DDD 可选分类、重叠与缺口检查
├── artifacts/domain-map/  # DOMAIN-MAP.md 模板与校验
├── artifacts/domain/      # DOMAIN-{BD-ID}.md 模板与校验
├── traceability/          # value-chains / capabilities / product-lines / views
├── profiles/              # 公司/解决方案层 Profile
└── tests/                 # 候选/正式绑定、重叠与缺口、六章与引用
```

## 公开输入输出与约束

- 输入：价值链/业务能力/产品线/系统映射、候选领域划分、已核实上游产物、Profile。
- 输出：`DOMAIN-MAP.md` 与 `DOMAIN-{BD-ID}.md`、领域候选与正式绑定状态、重叠/缺口报告、追溯矩阵。
- 公司层绑定已核实 `VC`、`BD`、`BSD-L1`、`CAP`；解决方案层维护 `PL`、`BSD-L2`；系统与领域多对多映射；新实体身份交 Authoring。领域文档与本体分开（本体归 Ontology）。
- 模板、规范、字段与局部只读校验归本包；Skill 负责授权与编排。

## 依赖与独立升级验收

- 依赖 `shared` 公开契约；不依赖其他阶段实现（可消费其公开产物）；不依赖 Skill/`dev/`。
- 验收：候选与正式实体绑定清晰；总览/六章结构完整；检索/校验可定位；稳定 ID 不复用；可点击链接仅指向现存文件。
