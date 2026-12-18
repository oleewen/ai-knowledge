# build · 实体构建与导航贡献（目标态）

> **定位**：消费有效变更计划、明确选定的已归档章节或已核实的直接修订请求，提炼并维护标准实体、引用与实体导航区块；依生效 Ontology Model 识别扩展属性与关系，把变更集交 Instance 应用。
> **边界**：事实核验与授权归 Governance；章节写入归 Archive；导航渲染归 Indexing Navigation、区块写入归 Blocks；本包不推进扫描基线，不重定义外部契约。现行数据流见 [production-lifecycle.md](../../contracts/production-lifecycle.md)。

## 文件级目标目录树

```text
agent/modules/knowledge/authoring/production/build/
├── README.md        # 边界、目录树、接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── select/          # 选择有效计划/已归档章节/定向维护请求
├── refine/          # 提炼候选实体与逻辑字段
├── map/             # 依生效 Model 映射扩展属性与关系
├── verify/          # 核对事实、身份、基线与授权
├── impact/          # 实体/引用/导航区块影响分析
├── plan/            # 受控不可变变更计划
├── execute/         # 经 Instance 应用新增/更新/保留/明确撤回
├── navigation/      # 声明并维护实体导航区块、提供已归档实体全集
└── tests/           # 首次新增、章节先行、直接修订、撤回与失败接续
```

## 数据流与交接

- 支持三种启动方式：消费 Handoff 已核验变更计划、从明确选定的已归档章节独立构建、定向维护已有实体；直接修订先形成受控计划并重新核验事实与授权。
- 依生效 Ontology Model 识别扩展属性与关系，交 Instance 应用新增、更新、保留或明确撤回的变更集；删除前核实依赖并取得专项授权。
- 章节、实体及受影响引用等必要产物全部验收后关闭交接；构建失败保留已验收章节及开放交接，重试先核对实体、章节与来源快照，只接续未完成环节。
- 向 Indexing Navigation 提供已归档实体的完整身份、标题、视角、路径与覆盖范围，核对预期全集后通过 Blocks 更新；Build 单独更新实体块不推进扫描基线。按需接入 Federation 与 Ontology Engine，未执行检查不得计为通过。

## 公开输入输出与验收

- 输入：有效变更计划或选定章节/定向请求、治理结果与授权、目标实体与基线快照、生效 Ontology Model、开放交接、已归档实体全集预期。
- 输出：实体与引用变更结果/快照、验收结论、实体导航区块与全集核对结果、开放交接状态与失败诊断。
- 依赖：`handoff`、`governance`、`overview`、Ontology Model、Instance、Indexing Navigation/Blocks；按需 Federation、Ontology Engine。与 Archive 共享已核验计划但不互设完成前提。
- 验收：首次新增实体无需预先存在；章节验收后可独立重试构建；直接修订需重新核验；撤回需专项授权；导航贡献不推进扫描基线；区块更新与 Indexing 交替时相互保留内容。
