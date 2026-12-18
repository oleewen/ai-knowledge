# Authoring 知识生产与维护（10 包，目标态）

> **定位**：知识从候选事实进入治理核验，经 overview 交接与生产流程归档、构建，再由维护流程合并、修订、标记。10 个独立发布包：公共 3（governance/overview/handoff）+ 生产 4（extract/distill/archive/build）+ 维护 3（merge/revise/tag）。现有契约见 [contracts/write-as-fact.md](contracts/write-as-fact.md)、[contracts/production-lifecycle.md](contracts/production-lifecycle.md)。
> **边界**：`authoring/`、`production/`、`maintenance/` 仅作导航不计数；Skill 负责语义判断、交互授权与编排；各阶段按公开产物交接，不串联调用下一阶段；实体与引用验收后关闭待办。

## 独立包与依赖矩阵

| 包 | 职责 | 直接依赖 |
| --- | --- | --- |
| `authoring/governance` | 来源/候选事实/冲突检测/核验裁决：HARD/SEMANTIC/POSSIBLE；PASS+授权写入门禁；非事实修正须差异证明 NOT_APPLICABLE | 领域 Model 契约；`handoff` 仅当变更进入交接（可选） |
| `authoring/overview` | 逻辑模型与三列表格分离；三点列 `[A]/[U]/[D]`；去重/归档/结清/关键词附录与生命周期 | `governance`（写事实时核验治理结果或调用） |
| `authoring/handoff` | 最小变更计划身份/格式/范围/基线/改动/前置/验收/恢复；检查点/快照/恢复；待办适配器 | `governance` 结果、`overview` 契约；按需 Collaboration `session/todo` 适配 |
| `production/extract` | 文件/目录/内联文本接入、分段、筛选、关键词/语义/混合提取、映射与计划 | `governance`、`overview`、Instance Document；不依赖 Tag 实现 |
| `production/distill` | 经 Federation 只读归属范围，逐级蒸馏（应用→系统→解决方案→公司）与覆盖缺口 | `governance`、`overview`、Federation 公开接口 |
| `production/archive` | 选择/映射/核对/章节组织/影响/计划/执行/结清/交接；章节验收后结清对应 overview 要点 | `governance`、`overview`、`handoff`、Instance Document（锚点局部写入） |
| `production/build` | 接续交接或选定已归档章节独立提炼实体；依生效 Model 识别扩展属性/关系；实体变更集交 Instance；实体及引用验收后关闭交接 | `governance`、`overview`、`handoff`、Indexing Navigation/Blocks、Instance、按需 Federation/Ontology Engine |
| `maintenance/merge` | 输入/分块/落位/比较/决议/计划/转换/执行；结构化实体经 Instance、知识正文经治理 | `governance`、`overview`、Instance（结构化实体）；源只读 |
| `maintenance/revise` | 意图/分类/关联发现/影响/计划/转换/执行；主文件/关联/回链分批验收 | `governance`、`overview`、Instance 与索引/联邦公开接口 |
| `maintenance/tag` | 词表/发现/匹配/标记/摘录/计划/执行；由用户选词；只供检索不作事实 | `overview`（局部更新附录/章节标记/摘录）；不接治理写事实 |

> 公共三包核心互相独立，各自维护 Profile 并按身份/版本组合；生产/维护包按阶段公开产物交接；不得串联调用下一阶段；模块不得反向依赖 Skill 或 `dev/`。

## 文件级目标目录树

```text
agent/modules/knowledge/authoring/
├── README.md                 # 组导航、依赖矩阵与交接顺序
├── contracts/                # 现行契约（write-as-fact、production-lifecycle）
├── authoring/                # 公共包导航（不计数）
│   ├── governance/           # [1/10] 来源/候选事实/冲突/核验/Profile
│   ├── overview/             # [2/10] model/delta/lifecycle/formats/profiles/templates/repository
│   └── handoff/              # [3/10] model/contracts/checkpoints/snapshots/recovery/adapters/todo
├── production/               # 生产包导航（不计数）
│   ├── extract/              # [4/10] 接入/分段/筛选/提取/映射/计划
│   ├── distill/              # [5/10] 选择/采集/抽象/聚合/映射/计划/分层 Profile
│   ├── archive/              # [6/10] 选择/映射/核对/章节组织/影响/计划/执行/结清/交接
│   └── build/                # [7/10] 选择/提炼/映射/核对/影响/计划/执行/导航/交接
└── maintenance/              # 维护包导航（不计数）
    ├── merge/                # [8/10] 输入/分块/落位/比较/决议/计划/转换/执行
    ├── revise/               # [9/10] 意图/分类/关联/影响/计划/转换/执行
    └── tag/                  # [10/10] 词表/发现/匹配/标记/摘录/计划/执行
```

## 交接顺序与恢复语义

1. **治理**：候选事实带来源、范围与操作；事实变更须 PASS + 有效写入授权；CONFLICT/UNVERIFIED 阻断；非事实修正须以差异证明 `NOT_APPLICABLE`。
2. **Overview**：逻辑模型与三列表格分离；第三列只存待归档 `[A]/[U]/[D]`；未提及不推断删除。
3. **Handoff**：每个可独立验收的知识变更单元复用一条开放待办（Collaboration 生命周期）；记录检查点、来源定位与快照；不建永久证据库/独立 EVID，不向实体正文或元数据写流程状态；接续前核对快照与已验收产物，保护后续编辑。
4. **Archive → Build**：涉及实体新增/变更时先登记交接，再经 Instance Document 按锚点写章节；章节验收后结清对应 overview 要点；build 可从明确选定已归档章节独立构建（首次新增实体不要求预先存在），构建失败保留已验收章节与开放交接；删除前核实依赖并取得专项授权；待同步期间下游读当前实体并标受影响字段，需要最新事实的发布操作阻断，实体及受影响引用验收后关闭待办。
5. **持久决策摘录**：调用 Decision 查询有效结论并复核一致性；业务知识正文只摘录已确认要点，不直接链接 ADR，未核实内容不得作为事实写入。
6. **合并/修订/标记**：merge 保护未采纳内容与源文件、结构化实体经 Instance；revise 分离检索与写入授权、分批验收、未闭合一致性问题阻断整体通过；tag 由用户选词，只供检索，不作事实依据。

## 版本、依赖与升级验收

- 包、数据契约、Profile、恢复记录分别管理版本；兼容时接续，不兼容时显式转换或阻断。
- 维护模块通用处理可独立使用；目标缺必需治理能力时阻断；治理结果/证据在过程材料，不写实体正文。
- 验收：隔离安装、直接依赖无环、并发保护、失败接续；来源证据口径一致；Archive 与 Build 交接顺序；Overview 的提取、蒸馏、归档、构建分别对应目标入口 `kn-extract`、`kn-distill`、`kn-archive`、`kn-build`，切换时逐项核对链接意图；可点击链接只指向现存文件（如 `contracts/write-as-fact.md`）。
