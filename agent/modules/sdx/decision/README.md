# decision · 决策记录与台账（目标态）

> **定位**：ADR（库或项目稳定 ID + `ADR-{序号}`，至少三位不复用）与 `CONTEXT.md` 派生分类/编号/要点/状态/范围/来源/替代关系与 ADR 链接；区分业务取舍、阶段设计决定与持久 ADR。现行契约见 [contracts/adr.md](contracts/adr.md)、[contracts/lifecycle.md](contracts/lifecycle.md)。

## 文件级目标目录树

```text
agent/modules/sdx/decision/
├── README.md                 # 边界、产出、目录树与验收
├── manifest.yaml             # 身份/版本/公开导出（目标态）
├── model/                    # ADR、状态、审批、适用范围与稳定 topic 模型
├── assessment/               # 决策识别、风险/可逆性/公共承诺/合规筛选
├── resolution/               # 冲突裁决、替代链（无环）与合并/拆分
├── lifecycle/                # Proposed→Accepted/Rejected/Withdrawn、Deprecated、Superseded
├── artifacts/adr/            # ADR 正文六章（背景问题/驱动/方案比较/理由/后果/关联演进）
├── artifacts/context/        # CONTEXT.md 派生台账模板
├── traceability/             # 阶段引用位置与反向影响
├── handoff/                  # 仅当决策未决/冲突/失效/占位/无法核实阻断交接
├── profiles/{common,knowledge} # 决策 Profile
├── validation/               # 只读校验：编号/归档/审批/替代无环/台账一致性
└── tests/                    # 状态转换、替代环、跨库同号、台账重建拒绝、局部阻断
```

## 公开输入输出与约束

- ADR 正文为权威，`CONTEXT.md` 由正文派生；显式预览差异与重建；重号、解析失败或扫描不全时禁止覆盖。
- 状态：新 ADR 默认 `Proposed`，可转 `Accepted`/`Rejected`/`Withdrawn`；审批人/时间/依据记录，明确批准后同轮生效；`Accepted` 可废弃 `Deprecated`，两者可转 `Superseded`；实质变更新建 ADR，替代获批且范围完整后生效；旧记录只读，迁移不补造审批证据。
- 业务取舍归 Qn，阶段取舍归 DD；各阶段按长期影响、撤销成本、公共承诺、安全合规识别 ADR；改变业务或集成边界回 Analysis；Architecture/Design 持久 DD 必须复用或发起 ADR。
- 归属库或项目稳定 ID 与本地编号定位；分别表达类别、业务归属、适用范围、稳定 topic；四层按实际影响归属；写前查重，同结论复用，冲突裁决，遵循上层强制约束（例外需授权）。
- `CONTEXT.md` 台账含分类/编号/要点/状态/范围/主要来源/替代关系与 ADR 链接；阶段校验具体引用位置与关联；仅阻断依赖未决/冲突/失效/占位/无法核实决策的交接；复用 Shared 分析影响，按需投影到 Ontology。

## 依赖与独立升级验收

- 依赖 `shared` 公开契约；不依赖 Skill/`dev/`；Ontology 投影为按需公开接口。
- 验收：状态转换、替代无环、跨库同号与同主题冲突裁决、台账重建拒绝覆盖、局部阻断；可点击链接仅指向现存 contracts。
