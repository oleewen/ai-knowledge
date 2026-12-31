# 写入即事实与冲突门禁

> **定位**：所有知识正文写入前的统一事实冲突契约。`C` 只授权写入范围，不授权绕过冲突。技能 workflow 负责如何扫描；本文件负责门禁状态、范围和记录。

## 1. 核心规则

任何写入 `knowledge/**` 业务正文的动作都提交事实声明。写入前必须：

1. 生成候选事实。
2. 执行三级冲突扫描。
3. 闭合所有 `HARD`、`SEMANTIC`、`POSSIBLE` 冲突。
4. 重读来源与目标快照。
5. 取得 `PASS` 门禁和当前写入授权。

任一冲突未闭合，或相关范围不可读，禁止写入。不得用“先写入、后标待确认”绕过。

## 2. 三级冲突

| 级别 | 判定 | 扫描范围 | 处理 |
| --- | --- | --- | --- |
| `HARD` | 同 ID、同完整身份、同层级身份、重复落盘 | 当前可读联邦全范围 | 自动阻断；按身份规则消解 |
| `SEMANTIC` | 同概念不同定义、同属性不同值、同关系不同目标、归属或层级冲突 | 目标知识层、直接引用实体、同视角相邻实体、章节和对应 overview | 人工或治理裁决后重扫 |
| `POSSIBLE` | 标题、别名、关键词或同义词相近，但尚未证明等同 | 目标知识层及相邻视角 | 确认是否同一概念；未确认前阻断 |

相关范围不可读时记 `UNVERIFIED`。`UNVERIFIED` 不是无冲突，也不得写入受影响事实。不得默认对全联邦正文执行语义扫描；身份冲突仍扫可读全联邦。

## 3. 事实优先级

1. 首次定义层主定义高于下游引用。
2. 当前知识库 SSOT 高于新候选；新来源覆盖旧事实前先裁决。
3. 隔离候选以正式分支已验收章节和同版本绑定来源为准，优先于过期派生实体。overview 不参与正式查询。切换前现行库仍以实体正文为准。
4. 治理规则高于项目局部约定。
5. 同优先级冲突没有自动胜者，必须人工裁决。

## 4. 允许的裁决动作

| 动作 | 含义 |
| --- | --- |
| `update_existing` | 更新既有事实，并同步受影响引用或摘要 |
| `limit_scope` | 缩小候选事实的作用域，避免覆盖其他事实 |
| `reject_candidate` | 拒绝候选，不写入目标 |
| `governance_decision` | 提交治理流程裁决并记录依据 |

裁决后必须重读来源与目标，重新执行冲突扫描。来源或目标快照变化时，本轮门禁失效。

## 5. 门禁状态

结果使用 `facts.conflict_check`：

| 值 | 写入许可 | 含义 |
| --- | --- | --- |
| `PASS` | 允许 | 扫描完成，无未闭合冲突，快照未变 |
| `CONFLICT` | 禁止 | 至少一个 `HARD`、`SEMANTIC` 或 `POSSIBLE` 冲突未闭合 |
| `UNVERIFIED` | 禁止 | 相关范围不可读、快照变化或覆盖不完整 |
| `NOT_APPLICABLE` | 允许 | 仅限不改业务含义的排版、错字、链接或格式修正；须有 diff 证明并写明原因 |

## 6. 门禁记录

写入确认书、会话预览或 `kn-build` 可选 `extraction_report.md` 中记录：

```yaml
facts:
  conflict_check:
    result: PASS # PASS | CONFLICT | UNVERIFIED | NOT_APPLICABLE
    reason: ""
    scan_scope:
      hard: []
      semantic: []
      possible: []
    conflicts:
      - level: SEMANTIC # HARD | SEMANTIC | POSSIBLE
        status: CLOSED # OPEN | CLOSED
        item: ""
        evidence: ""
    resolution: update_existing # update_existing | limit_scope | reject_candidate | governance_decision | none
    source_snapshots:
      - path: ""
        sha256: ""
    target_snapshots:
      - path: ""
        sha256: ""
    write_authorization: ""
```

规则：

- `result: PASS` 时 `conflicts` 可为空，但 `scan_scope`、快照和授权不得为空。
- `result: CONFLICT` 只能出现在写入前预览或确认书，不得随写入落盘。
- `result: UNVERIFIED` 须写明不可读范围或失效快照。
- `NOT_APPLICABLE` 须写明非事实修正原因，并用 diff 证明无语义变化。
- 不把冲突状态写入实体正文或 frontmatter；门禁记录只留在过程材料。

## 7. 各技能最低覆盖

| 技能 | 最低事实范围 |
| --- | --- |
| `kn-build` | 新实体与更新实体的 ID、定义、属性、关系、归属和重复落盘 |
| `kn-archive` | 目标章节写入内容与对应实体、同章节、overview 行 |
| `kn-extract` | 候选 A/U/D 与目标行、同层事实和直接引用实体 |
| `kn-distill` | 全量新增冲突分区与目标 overview 同层表行 |
| `doc-revise` | 事实、属性、关系、术语含义变化；纯排版或错字按 `NOT_APPLICABLE` |
| `kb-init` | 仅补建元数据与入口骨架；不改正文事实时 `NOT_APPLICABLE` |
| `kb-migrate` | 迁移产生正文事实变化；仅结构转换且 diff 证明无语义变化时跳过 |

## 8. 红牌

出现以下任一情况，停止写入并重新扫描或请求裁决：

- 用 `C`、进度压力或“先落盘后修复”替代冲突裁决。
- 把未决冲突标成 `NOT_APPLICABLE`。
- 只查目标文件，未查直接引用、相邻实体、章节或 overview。
- 相关范围不可读却写 `PASS`。
- 冲突裁决后未重读快照或未重扫。
- 把 `facts.conflict_check` 写进实体 frontmatter 或正文。
