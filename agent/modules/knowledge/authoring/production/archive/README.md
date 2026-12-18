# archive · 章节归档（目标态）

> **定位**：把已核实知识按锚点局部写入所属视角章节，章节验收后结清对应 overview 要点；涉及实体变更先登记交接。
> **边界**：事实核验与授权归 Governance；章节写入经 Instance Document；不直接改结构化实体；构建失败仅重试失败环节（不重复写已验收章节）。现行数据流见 [production-lifecycle.md](../../contracts/production-lifecycle.md)。

## 文件级目标目录树

```text
agent/modules/knowledge/authoring/production/archive/
├── README.md        # 边界、目录树、接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── select/          # 选择 overview 行/来源与范围
├── map/             # 映射到视角章节/锚点
├── verify/          # 核对证据、冲突与授权
├── organize/        # 章节组织与结构校验
├── impact/          # 影响分析（实体/引用/待办）
├── plan/            # 不可变写入计划
├── execute/         # 经 Instance 局部无损写入章节
├── settle/          # 章节验收后结清 overview 对应要点
├── handoff/         # 涉及实体新增/变更时先登记开放交接
└── tests/           # 中断/接续/已验收章节不重写/结清失败仅重试结清
```

## 数据流与交接

- 数据流：overview → 已归档 chapters → 实体；涉及实体新增/变更时，**先登记交接**（记录拟写章节锚点与目标实体），再写章节；章节验收后结清对应 overview 要点（只更新流程状态）。
- 首次新增实体无需预先存在；构建失败保留已验收章节及开放交接；结清回写失败只重试结清，不重复写章节。
- 冲突未裁决不得归档；未核实内容不得作为事实写入；标签仅用于检索。

## 公开输入输出与验收

- 输入：overview 要点/来源证据、治理结果与授权、目标章节与基线快照、开放交接（若涉及实体变更）。
- 输出：章节局部写入结果/快照、验收结论、结清的 overview 状态、开放交接与失败诊断。
- 依赖：`governance`、`overview`、`handoff`、Instance Document（锚点局部写入）；不影响 `build` 独立启动（build 可读明确选定已归档章节）。
- 验收：先登记后写章节；章节验收独立于实体构建；中断可核对章节状态并处理遗留待办；构建失败接续；结清失败可单独重试。
